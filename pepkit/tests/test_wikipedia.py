"""Articles are read once a month or two, and reduced to what describes their subject."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from followthemoney.settings import USER_AGENT
from httpx2 import Client, HTTPStatusError, MockTransport, Request, Response
from sqlalchemy import update

from pepkit import Cache
from pepkit.cache import wikipedia_article
from pepkit.wikipedia import WikipediaClient, to_text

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
    ],
    ids=["infobox", "succession", "prose", "noise"],
)
def test_text_keeps_what_describes_the_subject(html: str, text: str) -> None:
    assert to_text(f"<html><body>{html}</body></html>") == text
