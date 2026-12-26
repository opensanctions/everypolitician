"""Read Wikipedia articles as plain text that a model can quote from."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta
from functools import cached_property
from urllib.parse import quote, unquote
from zlib import crc32

from followthemoney.settings import USER_AGENT
from httpx2 import Client, HTTPStatusError, Response
from lxml import html as lxml_html
from lxml.html import HtmlElement

from pepkit.cache import Cache
from pepkit.requests import fetch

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
# Joining the text nodes of a cell leaves spaces no writer would put there.
STRAY_SPACE = re.compile(r"\s+(?=[,.;:)])|(?<=\()\s+")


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


class WikipediaClient:
    """Fetch articles through the cache, within the request budget jobs share.

    Sends the user agent set by `FTM_USER_AGENT`. An article is reused for 30 to 60
    days; `refresh` fetches each article anew, once per client.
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
        if not LANG.fullmatch(lang):
            raise ValueError(f"Not a Wikipedia language code: {lang!r}")
        title = " ".join(title.replace("_", " ").split())
        key = (lang, title)
        if not self.refresh or key in self._refreshed:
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
        self._refreshed.add(key)
        return article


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


def _classes(element: HtmlElement) -> str:
    return (element.get("class") or "").lower()


def _is_noise(element: HtmlElement) -> bool:
    if element.tag in DROP_TAGS:
        return True
    classes = _classes(element)
    if element.tag == "sup":
        return "reference" in classes or "mw-ref" in classes
    # English marks its succession boxes `noprint` as well.
    return SUCCESSION not in classes and any(c in classes for c in DROP_CLASSES)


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
