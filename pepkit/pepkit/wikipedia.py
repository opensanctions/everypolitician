"""Find Wikipedia articles, and read them as text that a model can quote from."""

import json
import logging
import re
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from datetime import timedelta
from functools import cached_property
from typing import Any
from urllib.parse import quote, unquote
from zlib import crc32

from followthemoney.settings import USER_AGENT
from httpx2 import Client, HTTPStatusError, Response
from lxml import html as lxml_html
from lxml.html import HtmlElement

from pepkit.cache import Cache
from pepkit.requests import fetch, request

log = logging.getLogger(__name__)
API = "https://{lang}.wikipedia.org/w/api.php"
PAGE_HTML = "https://{lang}.wikipedia.org/w/rest.php/v1/page/{title}/html"
LANG = re.compile(r"[a-z]{2,}(-[a-z]+)*")
# How long an article is reused, in days. Spread by title, so that the articles one
# run fetched together don't all expire together.
MIN_DAYS, MAX_DAYS = 30, 60

HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
BLOCKS = ("p", "li", "dd", "dt", "blockquote", "pre")
DROP_TAGS = ("style", "script", "link", "meta", "figure", "audio", "video")
# Parts of a class name that mark navigation, references and maintenance notices.
# They differ per wiki: German has "navileiste" where English has "navbox".
DROP_CLASSES = (
    "navbox",
    "navileiste",
    "klappleiste",
    "navigatie",
    "hatnote",
    "reflist",
    "mw-references",
    "references-small",
    "authority-control",
    "mw-editsection",
    "metadata",
    "noprint",
    "sistersite",
    "sisterproject",
    "ambox",
)
SUCCESSION = "succession-box"
# Marks a value that a template took from Wikidata.
WIKIDATA_VALUE = "wikidata-claim"
# Infobox parameters that only choose a picture, which says nothing about the subject.
PICTURE_PARAMS = ("image", "imagesize", "image_size", "caption", "alt")
# Joining the text nodes of a cell leaves spaces no writer would put there.
STRAY_SPACE = re.compile(r"\s+(?=[,.;:)])|(?<=\()\s+")


@dataclass(frozen=True)
class Page:
    """An article that a category or list names. `qid` is its Wikidata item, if any."""

    lang: str
    title: str
    page_id: int
    qid: str | None


@dataclass(frozen=True)
class Article:
    """One revision of an article. `title` is the page it was found at."""

    lang: str
    title: str
    # Survives a rename, unlike the title.
    page_id: int
    revision: int
    html: str

    @property
    def revision_url(self) -> str:
        """Link to the text as it was read, for citing it as a source."""
        title = quote(self.title.replace(" ", "_"), safe="")
        base = f"https://{self.lang}.wikipedia.org/w/index.php"
        return f"{base}?title={title}&oldid={self.revision}"

    @cached_property
    def text(self) -> str:
        """The headings, prose, infobox and succession boxes, one item per line."""
        return to_text(self.html)

    @cached_property
    def external_links(self) -> list[str]:
        """The web addresses the article lists for further reading, each once, in order.

        Reach for it to find pages about the subject, such as its official site. What
        the article cites for single claims is left out, as are the links in its prose
        and in navigation and maintenance boxes.
        """
        return external_links(self.html)


class WikipediaClient:
    """List and fetch articles through the cache, within the budget jobs share.

    Sends the user agent set by `FTM_USER_AGENT`. What was read is reused for 30 to 60
    days; `refresh` reads everything anew, once per client.
    """

    def __init__(self, cache: Cache, http: Client, *, refresh: bool = False) -> None:
        self.cache = cache
        self.http = http
        self.refresh = refresh
        self._refreshed: set[tuple[str, str]] = set()

    def fetch_article(self, lang: str, title: str) -> Article | None:
        """Return the article a title leads to, or None if the wiki has no such page.

        Redirects are followed, so compare the article's `title` where it matters that
        the page is still about the same subject.
        """
        title = _title(lang, title)
        if not self.refresh or (lang, title) in self._refreshed:
            row = self.cache.get_article(lang, title, _max_age(lang, title))
            if row is not None:
                return Article(
                    lang, row["landed"], row["page_id"], row["revision"], row["html"]
                )
        path = quote(title.replace(" ", "_"), safe="")
        try:
            article = fetch(
                self.cache,
                self.http,
                PAGE_HTML.format(lang=lang, title=path),
                lambda response: _parse(lang, response),
                headers={"User-Agent": USER_AGENT},
                follow_redirects=True,
            )
        except HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return None
            raise
        self.cache.put_article(
            lang,
            title,
            landed=article.title,
            page_id=article.page_id,
            revision=article.revision,
            html=article.html,
        )
        self._refreshed.add((lang, title))
        return article

    def category(
        self,
        lang: str,
        name: str,
        depth: int = 0,
        exclude: Collection[str] = (),
        ignore: Collection[str] = (),
    ) -> list[Page]:
        """List the articles in a category and `depth` levels of its subcategories.

        `exclude` names subcategories to leave out with everything below them. Their
        articles still count where another branch holds them too. `ignore` does the same
        for a list shared by many categories, without a warning about names not found.
        Names go without the `Category:` prefix. Expect more than people: lists and
        offices are filed too.
        """
        unseen = {_title(lang, n) for n in exclude}
        pruned = unseen | {_title(lang, n) for n in ignore}
        level = [_title(lang, name)]
        seen = set(level)
        found: dict[int, Page] = {}
        for remaining in range(depth, -1, -1):
            below: list[str] = []
            for current in level:
                pages = self._listing(lang, f"Category:{current}")
                if not pages:
                    log.warning("%s: Category:%s is empty or missing", lang, current)
                for page in pages:
                    if page["ns"] == 0:
                        found[page["id"]] = _page(lang, page)
                    elif page["ns"] == 14:
                        # The prefix comes back in the language of the wiki.
                        sub = page["title"].partition(":")[2]
                        unseen.discard(sub)
                        if remaining and sub not in seen | pruned:
                            seen.add(sub)
                            below.append(sub)
            level = below
        for missing in sorted(unseen):
            log.warning("%s: excluded %s is not below %s", lang, missing, name)
        return list(found.values())

    def links(self, lang: str, title: str) -> list[Page]:
        """List the articles that an article links to, such as the members in a list.

        This includes the places, parties and events it mentions.
        """
        title = _title(lang, title)
        pages = self._listing(lang, title)
        if not pages:
            log.warning("%s: %s has no links or is missing", lang, title)
        return [_page(lang, page) for page in pages]

    def _listing(self, lang: str, title: str) -> list[dict[str, Any]]:
        if not self.refresh or (lang, title) in self._refreshed:
            cached = self.cache.get_listing(lang, title, _max_age(lang, title))
            if cached is not None:
                return cached
        if title.startswith("Category:"):
            query = {
                "generator": "categorymembers",
                "gcmtitle": title,
                "gcmtype": "page|subcat",
                "gcmlimit": "500",
            }
        else:
            query = {
                "generator": "links",
                "titles": title,
                "gplnamespace": "0",
                "gpllimit": "500",
                "redirects": "1",
            }
        pages = self._query(lang, query)
        self.cache.put_listing(lang, title, pages)
        self._refreshed.add((lang, title))
        return pages

    def _query(self, lang: str, query: dict[str, str]) -> list[dict[str, Any]]:
        """Read all batches of a listing. A page's item can come in a later batch."""

        def parse(result: dict[str, Any]) -> dict[str, Any]:
            if "error" in result:
                raise RuntimeError(f"Wikipedia query failed: {result['error']}")
            return result

        params = {
            "action": "query",
            "prop": "pageprops",
            "ppprop": "wikibase_item",
            "format": "json",
            "formatversion": "2",
            **query,
        }
        headers = {"User-Agent": USER_AGENT}
        pages: dict[int, dict[str, Any]] = {}
        more: dict[str, str] = {}
        while True:
            url = API.format(lang=lang)
            sent = {**params, **more}
            result = request(self.cache, self.http, url, sent, parse, headers=headers)
            for page in result.get("query", {}).get("pages", []):
                if page.get("missing"):
                    continue
                known = pages.setdefault(
                    page["pageid"],
                    {
                        "id": page["pageid"],
                        "ns": page["ns"],
                        "title": page["title"],
                        "qid": None,
                    },
                )
                known["qid"] = known["qid"] or page.get("pageprops", {}).get(
                    "wikibase_item"
                )
            more = result.get("continue", {})
            if not more:
                return list(pages.values())


def _title(lang: str, title: str) -> str:
    """Spell a title as the wiki does, and refuse a code that would leave Wikipedia."""
    if not LANG.fullmatch(lang):
        raise ValueError(f"Not a Wikipedia language code: {lang!r}")
    return " ".join(title.replace("_", " ").split())


def _page(lang: str, page: dict[str, Any]) -> Page:
    return Page(lang, page["title"], page["id"], page["qid"])


def _max_age(lang: str, title: str) -> timedelta:
    spread = crc32(f"{lang}:{title}".encode()) % (MAX_DAYS - MIN_DAYS + 1)
    return timedelta(days=MIN_DAYS + spread)


def _parse(lang: str, response: Response) -> Article:
    """Read the page's identity from the head of its Parsoid HTML."""
    root = lxml_html.fromstring(response.text)
    # The `about` address is localised, but always ends in the revision.
    revision = re.search(r"/revision/(\d+)$", root.get("about") or "")
    page_id = root.xpath("string(//meta[@property='mw:pageId']/@content)")
    href = str(root.xpath("string(//link[@rel='dc:isVersionOf']/@href)"))
    title = unquote(href.partition("/wiki/")[2]).replace("_", " ")
    if revision is None or not page_id or not title:
        raise ValueError(f"No page identity in {response.url}")
    return Article(
        lang, title, int(str(page_id)), int(revision.group(1)), response.text
    )


def to_text(html: str) -> str:
    """Reduce an article's Parsoid HTML to the parts that describe its subject.

    Table rows become one line each: `label: value` in an infobox, and cells separated
    by bars in a succession box. Other tables are left out.

    So are infoboxes that no editor filled in: they repeat the Wikidata item, and quoting
    them would make Wikidata look confirmed by Wikipedia. A wiki that mixes both sources
    in one infobox without marking the values still lets some through.
    """
    root = lxml_html.fromstring(html)
    for element in list(root.iter()):
        noise = isinstance(element, HtmlElement) and _is_noise(element)
        if noise and element.getparent() is not None:
            # Unlike remove(), this keeps the prose that follows the element.
            element.drop_tree()
    body = root.find("body")
    lines: list[str] = []
    for line in _lines(root if body is None else body):
        if line or (lines and lines[-1]):
            lines.append(line)
    return "\n".join(lines).strip()


def external_links(html: str) -> list[str]:
    """List the web addresses in the lists of links of an article's Parsoid HTML.

    Sections of external links are headed differently in every wiki, but all are
    lists, so a link counts if it is in a list item outside the references.
    """
    root = lxml_html.fromstring(html)
    urls: dict[str, None] = {}
    for link in root.iter("a"):
        url = (link.get("href") or "").strip()
        if "mw:ExtLink" not in (link.get("rel") or "").split():
            continue
        if not url.lower().startswith(("http://", "https://")):
            continue
        above = list(link.iterancestors())
        if any(e.tag == "li" for e in above) and not any(map(_is_noise, above)):
            urls[url] = None
    return list(urls)


def _classes(element: HtmlElement) -> str:
    return (element.get("class") or "").lower()


def _is_noise(element: HtmlElement) -> bool:
    if element.tag in DROP_TAGS:
        return True
    classes = _classes(element)
    if WIKIDATA_VALUE in classes or ("infobox" in classes and _is_unfilled(element)):
        return True
    if element.tag == "sup":
        return "reference" in classes or "mw-ref" in classes
    # English marks its succession boxes `noprint` as well.
    return SUCCESSION not in classes and any(c in classes for c in DROP_CLASSES)


def _is_unfilled(element: HtmlElement) -> bool:
    """Tell whether an element is a single template given no values, or just a picture."""
    match json.loads(element.get("data-mw") or "{}"):
        case {"parts": [{"template": {"params": params}}]}:
            return not any(
                value.get("wt", "").strip()
                for name, value in params.items()
                if name.lower() not in PICTURE_PARAMS
            )
    return False


def _lines(element: HtmlElement) -> Iterator[str]:
    for child in element:
        if not isinstance(child, HtmlElement) or not isinstance(child.tag, str):
            continue
        if child.tag == "table":
            classes = _classes(child)
            if "infobox" in classes or SUCCESSION in classes:
                yield ""
                for first, *rest in _rows(child):
                    if "infobox" in classes:
                        yield f"{first}: {' '.join(rest)}" if rest else first
                    else:
                        yield " | ".join([first, *rest])
                yield ""
        elif child.tag in HEADINGS:
            yield ""
            yield f"## {_prose(child)}"
            yield ""
        elif child.tag in BLOCKS:
            if text := _prose(child):
                yield text
        else:
            yield from _lines(child)


def _rows(table: HtmlElement) -> Iterator[list[str]]:
    """Yield the text of each row's cells, leaving out empty cells and rows."""
    for row in table.iter("tr"):
        # The rows of a nested table are already part of the cell that holds it.
        if next(row.iterancestors("table")) is not table:
            continue
        cells = [_cell(c) for c in row if c.tag in ("th", "td")]
        if cells := [c for c in cells if c]:
            yield cells


def _prose(element: HtmlElement) -> str:
    return _squash(str(element.text_content()))


def _cell(element: HtmlElement) -> str:
    # Cells stack spans with no space between them, as in "In office28 November 2021".
    return STRAY_SPACE.sub("", _squash(" ".join(str(t) for t in element.itertext())))


def _squash(text: str) -> str:
    # Templates put zero-width spaces where a line may break.
    return " ".join(text.replace("\u200b", " ").split())
