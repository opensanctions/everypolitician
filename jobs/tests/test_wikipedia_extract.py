import csv
import datetime
from collections.abc import Iterator
from pathlib import Path
from typing import Any, get_args

import pytest
from httpx2 import Client, MockTransport, Request, Response
from pepkit import Cache
from pepkit.refdata import refdata_path
from pepkit.wikidata import Item, WikidataClient
from pepkit.wikipedia import Article, Page, WikipediaClient
from pydantic import ValidationError
from yaml import safe_load

from jobs.wikipedia_extract.__main__ import TENURES
from jobs.wikipedia_extract.country import (
    COUNTRIES,
    CategoryEntry,
    Country,
    load,
)
from jobs.wikipedia_extract.extract import (
    Body,
    BodyType,
    Dated,
    Extraction,
    Held,
    Name,
    Tenure,
    check_names,
    check_stated,
    check_tenures,
    is_past,
    read_tenures,
)
from jobs.wikipedia_extract.seed import Candidate, seed, yields
from jobs.wikipedia_extract.select import in_scope, sample

TODAY = datetime.date(2026, 1, 1)
SWEEP = [
    {"category": "Ministers", "hint": "a minister"},
    {"article": "List of members"},
]
# Page ids by listing. Page 4 has no item; 3 is a party and 5 is on the ignore list.
LISTINGS = {"Category:Ministers": [1, 2, 3], "List of members": [2, 4, 5]}


@pytest.fixture
def http(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Client]:
    monkeypatch.setattr(Cache, "wait", lambda *args: None)

    def serve(request: Request) -> Response:
        params = request.url.params
        if request.url.host == "www.wikidata.org":
            return Response(
                200, json={"entities": {q: item(q) for q in params["ids"].split("|")}}
            )
        pages = []
        for n in LISTINGS[params.get("gcmtitle") or params["titles"]]:
            page: dict[str, Any] = {"pageid": n, "ns": 0, "title": f"P{n}"}
            if n != 4:
                page["pageprops"] = {"wikibase_item": f"Q{n}"}
            pages.append(page)
        return Response(200, json={"query": {"pages": pages}})

    with Client(transport=MockTransport(serve)) as http:
        yield http


def item(qid: str) -> dict[str, Any]:
    kind = "Q7278" if qid == "Q3" else "Q5"
    snak = {
        "snaktype": "value",
        "property": "P31",
        "datavalue": {"type": "wikibase-entityid", "value": {"id": kind}},
    }
    claim = {"id": f"{qid}$1", "rank": "normal", "type": "statement", "mainsnak": snak}
    empty = ("labels", "aliases", "sitelinks", "descriptions")
    blank: dict[str, Any] = {key: {} for key in empty}
    return blank | {"id": qid, "lastrevid": 1, "claims": {"P31": [claim]}}


def test_seed_lists_each_person_once_with_what_led_to_them(http: Client) -> None:
    country = Country.model_validate(
        {
            "code": "mt",
            "languages": ["en"],
            "sweep": SWEEP,
            "ignore": {"people": {"Q5": "a namesake"}},
        }
    )
    with Cache("sqlite://") as cache:
        wiki = WikipediaClient(cache, http)
        people = seed(country, wiki, WikidataClient(cache, http))
        rows = yields(country, wiki, people)
    assert [(p.key, p.hints, len(p.entries)) for p in people] == [
        ("Q1", ["a minister"], 1),
        ("Q2", ["a minister"], 2),
        ("en-4", [], 1),
    ]
    assert [(r.pages, r.people, r.only_here, r.unlinked) for r in rows] == [
        (3, 2, 1, 0),
        (3, 1, 0, 1),
    ]


def test_sweep_entries_default_to_the_first_language() -> None:
    sweep = [{"category": "Ministri", "lang": "mt"}, {"category": "Ministers"}]
    country = Country.model_validate(
        {"code": "mt", "languages": ["en", "mt"], "sweep": sweep}
    )
    assert [e.lang for e in country.sweep] == ["mt", "en"]


@pytest.mark.parametrize(
    "change",
    [
        {"rulez": {}},
        {"sweep": [{"category": "Ministers", "dept": 1}]},
        {"languages": []},
        {"languages": ["en/../x"]},
    ],
    ids=[
        "unknown-key",
        "unknown-entry-key",
        "no-language",
        "not-a-language",
    ],
)
def test_country_file_refuses_mistakes(change: dict[str, Any]) -> None:
    valid = {"code": "mt", "languages": ["en"], "sweep": SWEEP}
    Country.model_validate(valid)
    with pytest.raises(ValidationError):
        Country.model_validate(valid | change)


@pytest.mark.parametrize("code", sorted(p.stem for p in COUNTRIES.glob("*.yml")))
def test_every_country_file_loads(code: str) -> None:
    assert load(code).sweep


TEXT = """Minister for Gozo
In office 13 January 2020 – 1 March 2022
Mayor of Żebbuġ 2013–17
Mayor of Mosta 1968–71
Born: 7 December 1977"""
ARTICLES = [
    Article("mt", "X", 1, 1, "<html><body><p>Twieled fl-1977</p></body></html>"),
    Article("en", "X", 2, 2, f"<html><body><p>{TEXT}</p></body></html>"),
]


def tenure(body: Body | None = None, territory: str | None = "Malta") -> Tenure:
    return Tenure(
        title="Minister for Gozo",
        territory=territory,
        body=body,
        constituency=None,
        start=None,
        end=None,
        status="unknown",
        acting=False,
        quotes=["Minister for Gozo"],
    )


@pytest.mark.parametrize(
    "date, quotes, problem",
    [
        ("1977-12-07", ["Born: 7 December 1977"], None),
        ("1977-12-07", ["born:  7 december\n1977"], None),
        ("1977-12-07", ["He was born on 7 December 1977"], "quote not found"),
        ("1977-12-07", ["Born: 7 December 1977", "invented"], "quote not found"),
        ("1977-12-07", [" "], "quote not found"),
        ("1978", ["Born: 7 December 1977"], "year not in quote"),
    ],
    ids=["exact", "spacing-and-case", "reworded", "one-of-two", "blank", "other-year"],
)
def test_value_needs_a_quote_that_an_article_holds(
    date: str, quotes: list[str], problem: str | None
) -> None:
    (found,) = check_stated([Dated(value=date, quotes=quotes)], ARTICLES)
    assert found.problem == problem
    assert (found.source is ARTICLES[1]) == (problem != "quote not found")


@pytest.mark.parametrize(
    "printed, name, problem",
    [
        ("Joe Grima", "Joe Grima", None),
        ("Joe Grima (politician)", "Joe Grima", None),
        ("Lino (Carmel) Borda", "Lino Borda", None),
        ("Joe Borg", "Joe Borg", "name not found"),
    ],
    ids=["plain", "from-page-title", "inside-the-name", "not-printed"],
)
def test_names_are_printed_in_an_article_and_lose_their_brackets(
    printed: str, name: str, problem: str | None
) -> None:
    text = "<html><body><p>Joe Grima met Lino (Carmel) Borda.</p></body></html>"
    article = Article("en", "Joe Grima (politician)", 1, 1, text)
    (found,) = check_names([Name(value=printed, lang="en")], [article])
    assert (found.value.value, found.problem) == (name, problem)


@pytest.mark.parametrize(
    "title, start, end, quote, problem",
    [
        ("Mayor", "2013", "2017", "Mayor of Żebbuġ 2013-17", None),
        ("Mayor", "2013", "2022", "Mayor of Żebbuġ 2013–17", "year not in quote"),
        ("Mayor", "2017", "2013", "Mayor of Żebbuġ 2013–17", "ends before it starts"),
        ("Member", None, None, "Minister for Gozo", "ignored title"),
        ("Mayor", "1968", "1971", "Mayor of Mosta 1968–71", "ended too long ago"),
    ],
    ids=["shortened-year", "unquoted-end", "reversed", "ignored", "old"],
)
def test_tenure_needs_quoted_dates_in_order(
    title: str, start: str | None, end: str | None, quote: str, problem: str | None
) -> None:
    country = Country.model_validate(
        {
            "code": "mt",
            "languages": ["en"],
            "sweep": SWEEP,
            "ignore": {"titles": ["member"]},
        }
    )
    held = Tenure(
        title=title,
        territory=None,
        body=None,
        constituency=None,
        start=start,
        end=end,
        status="ended",
        acting=False,
        quotes=[quote],
    )
    (found,) = check_tenures([held], ARTICLES, country, TODAY)
    assert found.problem == problem


def dated(prop: str, *years: int | None) -> dict[str, Any]:
    rows = []
    for year in years:
        snak: dict[str, Any] = {"snaktype": "somevalue", "property": prop}
        if year is not None:
            value = {
                "time": f"+{year}-00-00T00:00:00Z",
                "precision": 9,
                "calendarmodel": "http://www.wikidata.org/entity/Q1985727",
            }
            datavalue = {"type": "time", "value": value}
            snak |= {"snaktype": "value", "datavalue": datavalue}
        rows.append({"id": f"Q1${year}", "rank": "normal", "mainsnak": snak})
    return {prop: rows}


@pytest.mark.parametrize(
    "claims, kept",
    [
        ({}, True),
        (dated("P570", 1980), True),
        (dated("P570", 1970), False),
        (dated("P570", 1970, 2024), True),
        (dated("P570", None), True),
        (dated("P569", 1880), False),
        (dated("P569", 1930), True),
    ],
    ids=[
        "undated",
        "died-in-the-period",
        "long-dead",
        "disputed-death",
        "died-unknown-when",
        "too-old",
        "living",
    ],
)
def test_people_past_relevance_are_out_of_scope(
    claims: dict[str, Any], kept: bool
) -> None:
    person = Item("Q1", {"id": "Q1", "claims": claims})
    assert in_scope(person, TODAY) == kept


def test_sample_draws_on_every_entry_and_grows_with_the_limit() -> None:
    big, small = (CategoryEntry(category=c, lang="en") for c in ("Big", "Small"))
    people = [Candidate(f"Q{n}", [Page("en", "X", n, None)], [big]) for n in range(20)]
    people += [Candidate("Q99", [Page("en", "Y", 99, None)], [small])]
    few = sample(people, 4)
    assert len(few) == 4
    assert "Q99" in {p.key for p in few}
    assert sample(people, 8)[:4] == few


@pytest.mark.parametrize(
    "name, body_type, kept",
    [
        ("Mosta", "agency", False),
        ("malta", "agency", False),
        ("Security Service of Malta", "security_service", True),
        ("Malta", "io", True),
        ("European Union", "io", False),
    ],
    ids=[
        "tenure-territory",
        "body-territory",
        "institution",
        "organisation-of-states",
        "the-union-itself",
    ],
)
def test_a_body_is_more_than_its_territory(
    name: str, body_type: BodyType, kept: bool
) -> None:
    country = Country.model_validate(
        {"code": "mt", "languages": ["en"], "sweep": SWEEP}
    )
    union = name == "European Union"
    body = Body(name=name, type=body_type, territory=name if union else "Malta")
    held = tenure(body, "Mosta")
    (found,) = check_tenures([held], ARTICLES, country, TODAY)
    assert found.problem is None
    assert (found.value.body is not None) == kept


def test_body_types_are_those_of_cadre_without_governments() -> None:
    with refdata_path("types.yml").open(encoding="utf-8") as fh:
        codes = {body["code"] for body in safe_load(fh)["bodies"]}
    assert set(get_args(BodyType)) == codes - {"government"}


@pytest.mark.parametrize(
    "born, died, held, past",
    [
        (None, "1511", None, True),
        (None, "1980-05", None, False),
        ("1850", None, "1880", True),
        ("1930", None, "1990", False),
        (None, None, None, False),
    ],
    ids=[
        "long-dead",
        "died-in-the-period",
        "all-long-ago",
        "old-but-active",
        "undated",
    ],
)
def test_people_their_articles_show_long_dead_are_past(
    born: str | None, died: str | None, held: str | None, past: bool
) -> None:
    tenure = Tenure(
        title="Bishop",
        territory=None,
        body=None,
        constituency=None,
        start=held,
        end=None,
        status="unknown",
        acting=False,
        quotes=["Bishop"],
    )
    output = Extraction(
        is_person=True,
        names=[],
        gender=None,
        birth_date=[Dated(value=born, quotes=["x"])] if born else [],
        death_date=[Dated(value=died, quotes=["x"])] if died else [],
        birth_place=[],
        citizenship=[],
        country=[],
        tenures=[tenure],
    )
    assert is_past(output, TODAY) == past


@pytest.mark.parametrize(
    "body_type, constituency, expected",
    [
        ("legislature", None, "Malta"),
        ("legislature", "South East", "South East"),
        ("io", None, None),
    ],
    ids=["seat", "seat-with-constituency", "commissioner"],
)
def test_an_office_in_an_eu_institution_belongs_to_the_union(
    body_type: BodyType, constituency: str | None, expected: str | None
) -> None:
    country = Country.model_validate(
        {"code": "mt", "languages": ["en"], "sweep": SWEEP}
    )
    seat = tenure(Body(name="EU body", type=body_type, territory="European Union"))
    seat = seat.model_copy(update={"constituency": constituency})
    (found,) = check_tenures([seat], ARTICLES, country, TODAY)
    assert found.value.territory == "European Union"
    assert found.value.constituency == expected


def test_tenures_are_read_back_as_they_were_extracted(tmp_path: Path) -> None:
    chair = tenure(Body(name="Fund", type="agency", territory=None))
    chair = chair.model_copy(update={"quotes": ["One", "Two"]})
    row = {
        **chair.model_dump(exclude={"quotes", "body"}),
        "key": "Q1",
        "body": "Fund",
        "body_type": "agency",
        "quote": "One […] Two",
        "url": "http://wiki",
    }
    with (tmp_path / "tenures.csv").open("w", encoding="utf-8", newline="") as fh:
        out = csv.DictWriter(fh, TENURES)
        out.writeheader()
        out.writerows([row, {**row, "problem": "quote not found"}])
    assert read_tenures(tmp_path / "tenures.csv") == [Held("Q1", chair, "http://wiki")]
