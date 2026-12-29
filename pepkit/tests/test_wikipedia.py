"""Articles are read once a month or two, and reduced to what describes their subject."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from followthemoney.settings import USER_AGENT
from httpx2 import Client, HTTPStatusError, MockTransport, Request, Response
from sqlalchemy import update

from pepkit import Cache
from pepkit.cache import wikipedia_article
from pepkit.wikipedia import WikipediaClient, external_links, to_text

PAGE = """<!DOCTYPE html>
<html about="//mt.wikipedia.org/wiki/Special:Redirect/revision/77"><head>
<meta property="mw:pageId" content="12"/>
<link rel="dc:isVersionOf" href="//mt.wikipedia.org/wiki/%C4%A0or%C4%A1_Abela"/>
</head><body><p>A politician.</p></body></html>"""


class Wiki:
    """A wiki where every title redirects to one page, except `Missing` and `Down`."""

    def __init__(self) -> None:
        self.requests: list[Request] = []

    def __call__(self, request: Request) -> Response:
        self.requests.append(request)
        title = request.url.path.split("/")[-2]
        if title == "Missing":
            return Response(404)
        if title == "Forbidden":
            return Response(403)
        if title != "Target":
            target = "/w/rest.php/v1/page/Target/html"
            return Response(307, headers={"Location": target})
        return Response(200, text=PAGE)


@pytest.fixture
def wiki(monkeypatch: pytest.MonkeyPatch) -> Wiki:
    monkeypatch.setattr("pepkit.cache.time.sleep", lambda delay: None)
    return Wiki()


@pytest.fixture
def http(wiki: Wiki) -> Iterator[Client]:
    with Client(transport=MockTransport(wiki)) as http:
        yield http


@pytest.fixture
def cache(tmp_path: Path) -> Iterator[Cache]:
    with Cache(f"sqlite:///{tmp_path / 'cache.db'}") as cache:
        yield cache


def test_article_names_the_page_and_revision_it_came_from(
    wiki: Wiki, http: Client, cache: Cache
) -> None:
    article = WikipediaClient(cache, http).fetch_article("mt", "G. Abela")
    assert article is not None
    assert (article.title, article.page_id, article.revision) == ("Ġorġ Abela", 12, 77)
    assert article.revision_url == (
        "https://mt.wikipedia.org/w/index.php?title=%C4%A0or%C4%A1_Abela&oldid=77"
    )
    assert article.text == "A politician."
    assert {r.headers["User-Agent"] for r in wiki.requests} == {USER_AGENT}


@pytest.mark.parametrize(
    "days, refresh, reused",
    [(29, False, True), (61, False, False), (0, True, False)],
    ids=["within-a-month", "after-two-months", "refresh"],
)
def test_articles_are_reused_for_one_to_two_months(
    wiki: Wiki, http: Client, cache: Cache, days: int, refresh: bool, reused: bool
) -> None:
    first = WikipediaClient(cache, http).fetch_article("mt", "Target")
    with cache.engine.begin() as conn:
        read = datetime.now(UTC) - timedelta(days=days)
        conn.execute(update(wikipedia_article).values(fetched_at=read))
    client = WikipediaClient(cache, http, refresh=refresh)
    # The spelling of a title makes no difference, and one refresh lasts a run.
    assert client.fetch_article("mt", "Target_") == first
    assert client.fetch_article("mt", "Target") == first
    assert len(wiki.requests) == (1 if reused else 2)


def test_only_a_missing_page_is_none(wiki: Wiki, http: Client, cache: Cache) -> None:
    client = WikipediaClient(cache, http)
    assert client.fetch_article("mt", "Missing") is None
    with pytest.raises(HTTPStatusError):
        client.fetch_article("mt", "Forbidden")
    with pytest.raises(ValueError, match="language code"):
        client.fetch_article("evil.example/", "Target")


LISTINGS: dict[str, list[str | int]] = {
    "Category:Ministri": ["Category:Finanzi", "Category:Familja", 1],
    "Category:Finanzi": ["Category:Ministri", 2, 3],
    "Category:Familja": ["Category:Tfal", 3, 4],
    "Category:Tfal": [5],
    "Lista": [1, 2],
}


def serve_listing(request: Request) -> Response:
    """List one page per batch, and name its item only in the batch after it."""
    params = request.url.params
    entries = LISTINGS.get(params.get("gcmtitle") or params["titles"], [])
    step = int(params.get("step", 0))
    entry = entries[step // 2] if entries else None
    body: dict[str, Any] = {}
    if isinstance(entry, str):
        title = entry.replace("Category", "Kategorija")
        page: dict[str, Any] = {"pageid": 100 + step, "ns": 14, "title": title}
        body["query"] = {"pages": [page]}
    elif entry is not None:
        page = {"pageid": entry, "ns": 0, "title": f"P{entry}"}
        if step % 2:
            page["pageprops"] = {"wikibase_item": f"Q{entry}"}
        gone = {"ns": 0, "title": "Gone", "missing": True}
        body["query"] = {"pages": [page, gone]}
    if step + 1 < 2 * len(entries):
        body["continue"] = {"step": str(step + 1)}
    return Response(200, json=body)


@pytest.mark.parametrize(
    "depth, exclude, ignore, found, warned",
    [
        (0, [], [], {1}, False),
        (1, [], [], {1, 2, 3, 4}, False),
        (2, ["Familja"], [], {1, 2, 3}, False),
        (2, [], ["Familja", "Slaten"], {1, 2, 3}, False),
        (2, ["Familja", "Slaten"], [], {1, 2, 3}, True),
    ],
    ids=["own-pages", "one-level", "excluded", "ignored", "excluded-but-not-below"],
)
def test_category_lists_the_articles_down_to_a_depth(
    wiki: Wiki,
    cache: Cache,
    caplog: pytest.LogCaptureFixture,
    depth: int,
    exclude: list[str],
    ignore: list[str],
    found: set[int],
    warned: bool,
) -> None:
    with Client(transport=MockTransport(serve_listing)) as http:
        client = WikipediaClient(cache, http)
        pages = client.category("mt", "Ministri", depth, exclude, ignore)
    assert {p.page_id for p in pages} == found
    assert all(p.qid == f"Q{p.page_id}" for p in pages)
    assert ("is not below" in caplog.text) == warned


def test_links_are_listed_once_until_they_expire(wiki: Wiki, cache: Cache) -> None:
    with Client(transport=MockTransport(serve_listing)) as http:
        pages = WikipediaClient(cache, http).links("mt", "Lista")
    assert [p.title for p in pages] == ["P1", "P2"]
    with Client(transport=MockTransport(lambda request: Response(500))) as http:
        assert WikipediaClient(cache, http).links("mt", "Lista") == pages


def infobox(params: str) -> str:
    template = f'{{"parts": [{{"template": {{"params": {params}}}}}]}}'
    row = "<tr><th>Nationality</th><td>Malta</td></tr>"
    return f"<table class='infobox' data-mw='{template}'>{row}</table>"


@pytest.mark.parametrize(
    "html, text",
    [
        (
            (
                "<table class='infobox'><tr><th colspan=2>Prime Minister</th></tr>"
                "<tr><td><span>In office</span><span>13 January 2020</span></td></tr>"
                "<tr><th>Born</th><td>1977<br/>(<a>Sliema</a> )</td></tr></table>"
            ),
            "Prime Minister\nIn office 13 January 2020\nBorn: 1977 (Sliema)",
        ),
        (
            (
                "<table class='wikitable succession-box noprint'><tr><td>Before</td>"
                "<td><b>Leader</b><br/>2020–present</td><td>Incumbent</td></tr></table>"
            ),
            "Before | Leader 2020–present | Incumbent",
        ),
        (
            (
                "<section><h2>Career</h2><p>Elected<sup class='mw-ref'>[1]</sup> in "
                "2017.</p><ul><li>Minister</li></ul></section>"
            ),
            "## Career\n\nElected in 2017.\nMinister",
        ),
        (
            (
                "<p>Kept.</p><div class='navbox'><p>x</p></div><style>x</style>"
                "<table class='wikitable'><tr><td>x</td></tr></table>"
            ),
            "Kept.",
        ),
        (
            infobox("{}") + "<p>Kept.</p>",
            "Kept.",
        ),
        (
            infobox('{"name": {"wt": " "}}') + "<p>Kept.</p>",
            "Kept.",
        ),
        (
            infobox('{"image": {"wt": "Ann.jpg"}}') + "<p>Kept.</p>",
            "Kept.",
        ),
        (
            infobox('{"name": {"wt": "Ann"}}'),
            "Nationality: Malta",
        ),
        (
            "<p>Kept<span class='wikidata-claim'>, copied</span>.</p>",
            "Kept.",
        ),
    ],
    ids=[
        "infobox",
        "succession",
        "prose",
        "noise",
        "infobox-from-wikidata",
        "infobox-with-blank-values",
        "infobox-with-only-a-picture",
        "infobox-filled-by-editors",
        "value-from-wikidata",
    ],
)
def test_text_keeps_what_describes_the_subject(html: str, text: str) -> None:
    assert to_text(f"<html><body>{html}</body></html>") == text


def test_external_links_are_those_the_article_lists() -> None:
    def link(url: str, rel: str = "mw:ExtLink nofollow") -> str:
        return f"<a rel='{rel}' href='{url}'>x</a>"

    html = (
        "<p>Prose " + link("https://example.org/in-prose") + "</p>"
        "<div class='navbox'><ul><li>"
        + link("https://example.org/nav")
        + "</li></ul></div>"
        "<div class='reflist'><ol class='mw-references'><li>"
        + link("https://example.org/cited")
        + "</li></ol></div><ul><li>"
        + link("https://example.org/official")
        + link("https://example.org/official")
        + link("./Other_article", "mw:WikiLink")
        + link("//example.org/no-scheme")
        + "</li></ul>"
    )
    assert external_links(f"<html><body>{html}</body></html>") == [
        "https://example.org/official"
    ]
