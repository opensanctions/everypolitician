"""Pages that may list an office's holders are proposed to cadre as candidates."""

import csv
import json
from io import StringIO
from unittest.mock import Mock

import pytest
from cadet import CadreClient, Position
from httpx2 import MockTransport, Request, Response
from pepkit.wikidata import Item
from pepkit.wikipedia import Article

from jobs.wd_pages import run
from tests.factories import Row, cited, claim, entity, link

STAMP = "2026-01-01T00:00:00Z"
STAMPS = {"created_at": STAMP, "updated_at": STAMP}
SITE = "https://gov.example"
OFFICE = Position.model_validate(
    {
        "id": 10,
        "position_type_code": "government.minister",
        "territory_id": 1,
        "receiving_territory_id": None,
        "body_id": None,
        "label": "Minister",
        "status": "active",
        "dissolution_date": None,
        "expected_size": None,
        "records": [{"namespace": "wikidata", "key": "Q10", **STAMPS}],
        "changed_at": STAMP,
        **STAMPS,
    }
)


def holder(qid: str, *urls: str, rank: str = "normal") -> Row:
    return entity(qid, qid, P31=[link("Q5")], P39=[cited(link("Q10", rank), *urls)])


def external(*urls: str) -> str:
    links = "".join(f"<a rel='mw:ExtLink' href='{url}'>x</a>" for url in urls)
    return f"<html><body><ul><li>{links}</li></ul></body></html>"


def propose(
    office: Row, holders: list[Row], html: str, known: list[Row], write: bool = True
) -> tuple[list[Row], list[Row]]:
    """Run the job for one office, returning its report and what it sent to cadre."""
    items = {i["id"]: i for i in (office, *holders)}
    sent: list[Row] = []

    def serve(request: Request) -> Response:
        assert request.url.path == "/api/1/positions/10/pages"
        if request.method == "POST":
            sent.append(json.loads(request.content))
            return Response(201, json={})
        return Response(200, json=known)

    wd, service, wiki = Mock(), Mock(), Mock()
    wd.fetch_items.side_effect = lambda keys: {
        q: Item(q, items[q]) for q in keys if q in items
    }
    service.batches.return_value = [{"person": Mock(qid=h["id"])} for h in holders]
    wiki.fetch_article.return_value = Article("en", "Minister", 1, 2, html)
    out = StringIO()
    with CadreClient(transport=MockTransport(serve)) as client:
        run(client, wd, service, wiki, [OFFICE], ["en"], write, out)
    return list(csv.DictReader(StringIO(out.getvalue()))), sent


def minister(**claims: list[Row]) -> Row:
    office = entity("Q10", "Minister", **claims)
    return {**office, "sitelinks": {"enwiki": {"title": "Minister"}}}


@pytest.mark.parametrize(
    ("office", "holders", "links", "expected"),
    [
        (
            minister(P856=[claim(f"{SITE}/ministry")], P973=[claim(f"{SITE}/about")]),
            [],
            [],
            [(f"{SITE}/ministry", "wikidata P856"), (f"{SITE}/about", "wikidata P973")],
        ),
        (
            minister(P1308=[cited(link("Q30"), f"{SITE}/holders#list")]),
            [],
            [],
            [(f"{SITE}/holders", "wikidata reference")],
        ),
        (
            minister(),
            [
                holder("Q30", f"{SITE}/cabinet", f"{SITE}/profile/30"),
                holder("Q31", f"{SITE}/cabinet#members", f"{SITE}/profile/31"),
                holder("Q32", f"{SITE}/profile/31", rank="deprecated"),
            ],
            [],
            [(f"{SITE}/cabinet", "wikidata P39 references")],
        ),
        (
            minister(),
            [],
            [f"{SITE}/history", "https://en.wikipedia.org/wiki/Minister"],
            [(f"{SITE}/history", "wikipedia en")],
        ),
        (
            minister(
                P856=[
                    claim("https://www.wikidata.org/wiki/Q10"),
                    claim("https://web.archive.org/web/2020/https://gov.example/"),
                    claim("https://www.google.com/search?q=minister"),
                    claim(f"{SITE}/old", "deprecated"),
                    claim("ftp://gov.example/list"),
                ]
            ),
            [],
            [],
            [],
        ),
        (
            minister(P856=[claim(f"{SITE}/ministry")]),
            [],
            [f"{SITE}/ministry"],
            [(f"{SITE}/ministry", "wikidata P856")],
        ),
    ],
    ids=[
        "stated-by-the-office",
        "cited-by-the-office",
        "cited-by-several-holders",
        "listed-by-its-article",
        "never-wikimedia-archives-or-searches",
        "found-twice-is-proposed-once",
    ],
)
def test_pages_about_an_office_become_candidates(
    office: Row, holders: list[Row], links: list[str], expected: list[tuple[str, str]]
) -> None:
    rows, sent = propose(office, holders, external(*links), [])
    assert [(r["url"], r["method"]) for r in rows] == expected
    assert [(p["url"], p["method"]) for p in sent] == expected
    assert {r["decision"] for r in rows} <= {"add"}


@pytest.mark.parametrize(
    ("known", "write", "sent"),
    [
        (["rejected"], True, [f"{SITE}/about"]),
        ([], False, []),
    ],
    ids=["a-page-cadre-has-is-left-alone", "a-dry-run-writes-nothing"],
)
def test_only_new_pages_are_written(
    known: list[str], write: bool, sent: list[str]
) -> None:
    office = minister(P856=[claim(f"{SITE}/ministry")], P973=[claim(f"{SITE}/about")])
    pages = [
        {
            "id": 1,
            "position_id": 10,
            "url": f"{SITE}/ministry",
            "status": status,
            "method": None,
            "read_at": None,
            "author": 1,
            **STAMPS,
        }
        for status in known
    ]
    rows, posted = propose(office, [], external(), pages, write)
    assert [p["url"] for p in posted] == sent
    assert [(r["decision"], r["page_status"]) for r in rows] == [
        ("known", "rejected") if known else ("add", ""),
        ("add", ""),
    ]
