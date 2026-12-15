"""Both directions of a Wikidata appointment must resolve to one office."""

import json
from datetime import date, timedelta
from io import StringIO
from typing import Any

import pytest
from cadet import CadreClient, Territory
from httpx2 import Client, MockTransport, Request, Response
from pepkit import Cache
from pepkit.positions import generic_positions
from pepkit.sparql import QLEVER, SparqlClient
from pepkit.tenures import Body, collect
from pepkit.wikidata import Claim, Item, WikidataClient

from jobs.wd_soe.__main__ import run
from jobs.wd_soe.discover import MUNICIPAL, SOE, Country, ownership, typed
from jobs.wd_soe.roles import ALIGNMENTS, GENERIC, ROLES
from jobs.wikidata.publish import Publisher, prepare
from jobs.wikidata.report import Report
from tests.test_wd_person import Row, cited, claim, entity, link, term, when

NOW = "2026-03-01T00:00:00Z"
TIMES = {"created_at": NOW, "updated_at": NOW}
BASE: Row = {
    **TIMES,
    "changed_at": NOW,
    "label": "X",
    "status": "active",
    "records": [],
    "expected_size": None,
}


def territory(qid: str, pk: int, parent: int | None = None) -> Territory:
    return Territory.model_validate(
        {
            **{k: v for k, v in BASE.items() if k != "expected_size"},
            "id": pk,
            "level": "national" if not parent else "municipal",
            "code": None,
            "is_country": not parent,
            "parent_id": parent,
            "population": None,
            "records": [{**TIMES, "namespace": "wikidata", "key": qid}],
        }
    )


def country() -> Country:
    return Country.from_territories(
        "Q183",
        [territory("Q183", 1), territory("Q9", 2, 1), territory("Q7", 3)],
        {
            SOE: {SOE},
            "Q800": {SOE},
            MUNICIPAL: {MUNICIPAL},
            "Q835400": {"Q835400", SOE},
        },
        date(2026, 1, 1),
    )


def company(**claims: list[Row]) -> Item:
    defaults = {"P31": [link(SOE)], "P17": [link("Q183")]}
    return Item("Q100", entity("Q100", "Example", **(defaults | claims)))


def test_control() -> None:
    scope = country()
    expired = when("1990-01-01")
    bank = Item("Q4", entity("Q4", "Bank", P127=[link("Q5")]))
    ministry = Item(
        "Q5",
        entity(
            "Q5",
            "Ministry",
            P31=[link("Q192350")],
            P1001=[link("Q9")],
            P17=[link("Q183")],
        ),
    )
    owners = {"Q4": bank, "Q5": ministry}
    region = entity(
        "Q8",
        "Region",
        P31=[link("Q261543")],
        P300=[{"rank": "normal", "mainsnak": {"datavalue": {"value": "AT-6"}}}],
    )
    assert scope.jurisdiction(
        company(P127=[link("Q8")]), {"Q8": Item("Q8", region)}
    ) == (None, "unresolved controlling territory Q8")
    assert scope.jurisdiction(
        company(P31=[link("Q1", "preferred"), link("Q800")]), {}
    ) == ("Q183", "")
    assert scope.jurisdiction(
        company(P31=[], P1454=[link(MUNICIPAL)], P749=[link("Q4")]), owners
    ) == ("Q9", "")
    assert scope.jurisdiction(company(P127=[link("Q9", P582=expired)]), {}) == (
        "Q183",
        "",
    )
    for item in [
        company(P31=[], P127=[link("Q183")]),
        company(P31=[link(SOE, P582=expired)]),
        company(P31=[link(SOE, P582={"mainsnak": {"snaktype": "somevalue"}})]),
        company(P31=[link("Q107378948"), link(SOE)]),
        company(P1454=[link("Q130285198")]),
        company(P31=[link(SOE, "deprecated")]),
        company(P31=[link("Q835400")]),
        company(P31=[link(MUNICIPAL)]),
        company(P1454=[link("Q111302220")]),
        company(P17=[link("Q7")]),
        company(P576=[expired]),
        company(P127=[link("Q9"), link("Q183")]),
        company(P1001=[link("Q8")]),
        company(P127=[link("Q8")]),
    ]:
        assert scope.jurisdiction(item, owners)[0] is None


@pytest.mark.parametrize(
    ("prop", "qualifier", "key"),
    [
        ("P169", None, "ceo"),
        ("P1037", None, "director"),
        ("P488", None, "chair"),
        ("P5052", None, "supervisory-member"),
        ("P5052", "Q15818143", "supervisory-chair"),
        ("P5052", "Q140686", "supervisory-chair"),
        ("P5052", "Q1127270", "supervisory-deputy"),
        ("P3320", None, "board-member"),
        ("P3320", "Q63858690", "supervisory-member"),
        ("P3320", "Q1127270", "deputy-chair"),
        ("P3320", "Q141755781", "executive-member"),
        ("P3320", "Q2824523", "board-member"),
        ("P3320", "Q19940089", "managing-director"),
        ("P3320", "Q1234", None),
        ("P3320", "unknown", None),
    ],
)
def test_roles(prop: str, qualifier: str | None, key: str | None) -> None:
    q = (
        link(qualifier)
        if qualifier and qualifier != "unknown"
        else {"mainsnak": {"snaktype": "somevalue"}}
    )
    role = ROLES.qualify(
        ROLES.seats[prop], Claim(link("Q42", P2868=q) if qualifier else link("Q42"))
    )
    assert (role.key if role else None) == key
    if qualifier:
        row = link("Q42", P2868=q)
        row["qualifiers"]["P2868"].append(link("Q9999")["mainsnak"])
        assert ROLES.qualify(ROLES.seats[prop], Claim(row)) is None


def rows(*values: dict[str, str]) -> Response:
    return Response(
        200,
        json={
            "results": {
                "bindings": [
                    {
                        k: {
                            "type": "uri",
                            "value": f"http://www.wikidata.org/entity/{v}",
                        }
                        for k, v in r.items()
                    }
                    for r in values
                ]
            }
        },
    )


def test_discovery(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pepkit.requests.time.sleep", lambda delay: None)

    def sparql(request: Request) -> Response:
        q = request.url.params["query"]
        if "?country" in q:
            return rows(
                {"item": "Q100" if "ps:P31" in q else "Q101", "country": "Q183"}
            )
        if "?actor" in q:
            return rows({"actor": "Q12"})
        if "wdt:P749" in q:
            return rows(
                {"item": "Q14", "owner": "Q13"}, {"item": "Q16", "owner": "Q15"}
            )
        return rows(
            {"item": "Q13", "owner": "Q12"},
            {"item": "Q15", "owner": "Q14"},
            {"item": "Q18", "owner": "Q9"},
            {"item": "Q20", "owner": "unknown"},
        )

    with Cache("sqlite://") as cache, Client(transport=MockTransport(sparql)) as http:
        service = SparqlClient(cache, http)
        assert typed(service, timedelta(days=1)) == {"Q183": {"Q100", "Q101"}}
        paths = ownership(
            SparqlClient(cache, http, QLEVER), "Q183", {"Q9"}, timedelta(days=1)
        )
        assert set(paths) == {"Q13", "Q14", "Q15", "Q18"}
        assert paths["Q15"] == {"Q15 P127 Q14 P749 Q13 P127 Q12"}


def test_presentation_and_publication(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pepkit.requests.time.sleep", lambda delay: None)
    writes: dict[str, Any] = {}

    def service(request: Request) -> Response:
        q = request.url.params["query"]
        if "?actor" in q:
            return rows()
        if "?owner" in q:
            return rows({"item": "Q600", "owner": "Q183"})
        if "?person" in q:
            return rows({"person": "Q201"})
        return rows()

    def api(request: Request) -> Response:
        if request.method == "GET":
            return Response(404, json={"detail": "no record"})
        assert request.method == "PATCH"
        path = request.url.path.split("/api/1/")[-1]
        assert path not in writes
        writes[path] = json.loads(request.content)
        return Response(201, json={"id": 1, "facts": {}})

    first = cited(
        term("first", "Q200", P580=when("1998-06-00", 10), P582=when("2001-00-00", 9)),
        "https://example.org/roster",
    )
    body = company(
        P3320=[
            first,
            term("second", "Q200", "preferred"),
            term("third", "Q201"),
            term("old", "Q202", "deprecated"),
            term("unknown", "Q200", P2868=link("Q999")),
        ],
        P856=[claim({"invalid": "url"})],
    )
    person = entity(
        "Q201",
        "Jones",
        P31=[link("Q5")],
        P39=[
            {"id": "q201$generic", **link("Q2824523", P2389=link("Q100"))},
            {
                "id": "Q201$unresolved",
                **link("Q2824523", P2389=link("Q100"), P2868=link("Q9999")),
            },
            {
                "id": "Q201$ambiguous",
                **link("Q2824523", P108=link("Q100"), P2389=link("Q101")),
            },
        ],
    )
    with (
        Cache("sqlite://") as cache,
        Client(transport=MockTransport(service)) as http,
        CadreClient(transport=MockTransport(api)) as client,
    ):
        cache.put_items(
            {
                "Q100": body.data,
                "Q200": entity("Q200", "Smith", P31=[link("Q5")]),
                "Q201": person,
                "Q110": entity(
                    "Q110", "No leaders", P31=[link(SOE)], P17=[link("Q183")]
                ),
            }
        )
        wd = WikidataClient(cache, http)
        queue = StringIO()
        run(
            client,
            wd,
            SparqlClient(cache, http),
            SparqlClient(cache, http, QLEVER),
            country(),
            {"Q100", "Q110"},
            Report("de", queue),
            1,
            False,
            ownership_only=True,
        )
        assert "ownership only" in queue.getvalue()
        assert "published" not in queue.getvalue()
        assert not writes
        for dry in (True, False):
            stream = StringIO()
            run(
                client,
                wd,
                SparqlClient(cache, http),
                SparqlClient(cache, http, QLEVER),
                country(),
                {"Q100", "Q110"},
                Report("de", stream),
                1,
                dry,
            )
            assert "ownership only" in stream.getvalue()
            assert "Q201$unresolved,unknown or conflicting role" in stream.getvalue()
            assert "1998-06,2001" in stream.getvalue()
            assert (
                "possible duplicate" in stream.getvalue()
                and "ambiguous P39" in stream.getvalue()
            )
            if dry:
                assert not writes
    assert len(writes) == 9
    assert writes["bodies/r/wikidata/Q110"]["body_type_code"] == "soe"
    assert writes["persons/r/wikidata/Q201"]["facts"]["name"][0]["value"] == "Jones"
    office = writes["positions/r/wikidata-soe-seat/Q100-first"]
    assert office["body"] == {"namespace": "wikidata", "key": "Q100"}
    assert office["facts"]["name"][0]["value"] == "Member of the Board, Example"
    assert "wikidataId" not in office["facts"]
    assert office["position_type_code"] == "soe.board_member"
    assert {r["key"] for r in office["same_as"]} == {
        "Q100-second",
        "Q100-third",
        "Q201-generic",
    }
    facts = writes["tenures/r/wikidata-soe-seat/Q100-first"]["facts"]
    assert facts["startDate"][0]["value"] == "1998-06"
    assert facts["endDate"][0]["source_url"] == "https://example.org/roster"
    assert writes["tenures/r/wikidata-p39/Q201-generic"]["person"]["key"] == "Q201"


def test_turnover_and_dedicated_office(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pepkit.requests.time.sleep", lambda delay: None)
    anchor = {"namespace": "wikidata-soe-seat", "key": "Q100-original"}
    old = {
        **BASE,
        "id": 2,
        "territory_id": 1,
        "body_id": 1,
        "position_type_code": "soe.senior_executive",
        "records": [{**anchor, **TIMES}],
    }
    facts = {
        "name": [
            {
                **anchor,
                **TIMES,
                "id": 3,
                "author": 1,
                "rank": "web",
                "origin": "wd_soe:ceo",
                "value": "CEO",
                "original_value": None,
                "source_url": None,
                "lang": "eng",
            }
        ]
    }

    def api(request: Request) -> Response:
        path = request.url.path
        if "/bodies/" in path:
            return Response(
                200,
                json={
                    **BASE,
                    "territory_id": 1,
                    "body_type_code": "soe",
                    "id": 1,
                    "seat_id": None,
                    "parent_id": None,
                    "facts": {},
                },
            )
        if path.endswith("/positions"):
            return Response(
                200, json={"results": [old], "total": 1, "offset": 0, "limit": 100}
            )
        if path.endswith(("/positions/2", "/Q100-original")):
            return Response(200, json={**old, "facts": facts})
        return Response(404, json={"detail": "unknown"})

    def sparql(request: Request) -> Response:
        if "p:P39/ps:P39" in request.url.params["query"]:
            return rows({"person": "Q201"})
        return rows()

    with (
        Cache("sqlite://") as cache,
        Client(transport=MockTransport(sparql)) as http,
        CadreClient(transport=MockTransport(api)) as client,
    ):
        cache.put_items(
            {
                "Q200": entity("Q200", "Smith", P31=[link("Q5")]),
                "Q201": entity(
                    "Q201",
                    "Jones",
                    P31=[link("Q5")],
                    P39=[{"id": "Q201$new", **link("Q500")}],
                ),
                "Q500": entity(
                    "Q500",
                    "Company Chief",
                    P279=[link("Q484876")],
                    P2389=[link("Q100")],
                ),
            }
        )
        wd = WikidataClient(cache, http)
        for dedicated in (False, True):
            body = Body(
                company(
                    P169=[term("fresh", "Q200")],
                    P2388=[link("Q500")] if dedicated else [],
                ),
                "Q183",
                ROLES,
            )
            collect(wd, SparqlClient(cache, http), {"Q100": body})
            plan = prepare(
                client,
                wd,
                Publisher(
                    "wd_soe",
                    "soe",
                    "wikidata-soe-seat",
                    country().areas,
                    alignments=ALIGNMENTS,
                ),
                body,
                {},
            )
            position = plan.positions["ceo"]
            assert position.existing == 2
            assert "position_type_code" not in position.data
            assert any("missing or deprecated" in issue for _, issue in body.issues)
            if dedicated:
                assert position.ref == client.ref("wikidata", "Q500")
                assert {r.key for r in position.data["same_as"]} == {
                    "Q100-original",
                    "Q100-fresh",
                    "Q201-new",
                }
                assert len(plan.tenures) == 2
            else:
                assert position.ref.key == "Q100-original"


def test_ownership_outage_keeps_typed_bodies(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pepkit.requests.time.sleep", lambda delay: None)

    def service(request: Request) -> Response:
        assert request.url.host == "query.wikidata.org"
        if "?owner" in request.url.params["query"]:
            return rows({"item": "Q700", "owner": "Q183"})
        return rows()

    def api(request: Request) -> Response:
        assert request.method == "GET"
        return Response(404, json={"detail": "no record"})

    stream = StringIO()
    with (
        Cache("sqlite://") as cache,
        Client(transport=MockTransport(service)) as http,
        CadreClient(transport=MockTransport(api)) as client,
    ):
        cache.put_items({"Q100": company().data})
        cache.defer("qlever.dev", 1500)
        report = Report("de", stream)
        run(
            client,
            WikidataClient(cache, http),
            SparqlClient(cache, http),
            SparqlClient(cache, http, QLEVER),
            country(),
            {"Q100"},
            report,
            1,
            True,
        )
        assert report.counts == {"incomplete": 1, "body": 1}
        assert "ownership discovery failed" in stream.getvalue()
        queue = Report("de", StringIO())
        run(
            client,
            WikidataClient(cache, http),
            SparqlClient(cache, http),
            SparqlClient(cache, http, QLEVER),
            country(),
            {"Q100"},
            queue,
            1,
            False,
            ownership_only=True,
        )
        assert queue.counts == {"review": 1}


def test_scoped_titles_cannot_be_imported_as_standalone_positions() -> None:
    assert GENERIC.keys() <= generic_positions()
    assert ALIGNMENTS.get(GENERIC["Q623268"].key) == "soe.senior_executive"
    assert ALIGNMENTS.get(GENERIC["Q428322"].key) == "soe.head"
    assert ALIGNMENTS.get(GENERIC["Q1255921"].key) is None


def test_country_and_kingdom() -> None:
    nl = territory("Q55", 1)
    nl.records.extend(territory("Q29999", 1).records)
    scope = Country.from_territories(
        "Q55",
        [nl],
        {SOE: {SOE}},
        date(2026, 1, 1),
    )
    assert scope.country_qids == {"Q55", "Q29999"}
    for countries in [["Q55"], ["Q29999"], ["Q29999", "Q55"]]:
        assert scope.jurisdiction(company(P17=[link(q) for q in countries]), {}) == (
            "Q55",
            "",
        )
