"""What Wikidata links to a state enters cadre where it belongs, and without a type."""

import json
from datetime import date, timedelta
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from cadet import CadreClient
from httpx2 import Client, MockTransport, Request, Response
from pepkit import Cache
from pepkit.cadre.session import Session
from pepkit.llm import Inference
from pepkit.resolve import Resolver
from pepkit.wikidata import QLEVER, Item, SparqlClient, WikidataClient

from jobs.wd_bodies import SOURCE, run
from jobs.wd_bodies.country import Country
from jobs.wd_bodies.discover import (
    BUSINESS,
    MUNICIPAL,
    PARTY,
    SOE,
    SPORTS,
    discover,
    reviewed_classes,
)
from tests.factories import (
    NAMER,
    Row,
    company,
    country,
    entity,
    link,
    territory,
    when,
)

EXPIRED = when("1990-01-01")
CODE = {"rank": "normal", "mainsnak": {"datavalue": {"value": "AT-6"}}}
OWNERS = {
    q: Item(q, entity(q, q, **claims))
    for q, claims in {
        "Q4": {"P127": [link("Q5")]},
        "Q5": {
            "P31": [link("Q192350")],
            "P1001": [link("Q9")],
            "P17": [link("Q183")],
        },
        "Q6": {"P17": [link("Q7")]},
        "Q8": {"P31": [link("Q261543")], "P300": [CODE]},
        "Q20": {"P31": [link(PARTY)], "P17": [link("Q183")]},
        "Q21": {"P31": [link(SPORTS)], "P17": [link("Q7")]},
        "Q22": {"P31": [link("Q999")], "P17": [link("Q183")]},
    }.items()
}


def classed(*qids: str, **claims: list[Row]) -> Item:
    return company(P31=[link(q) for q in qids], **claims)


@pytest.mark.parametrize(
    "item, found_by, area",
    [
        (company(P31=[link("Q1", "preferred"), link("Q800")]), "marked", "Q183"),
        (company(P127=[link("Q9", P582=EXPIRED)]), "marked", "Q183"),
        (classed(MUNICIPAL, P749=[link("Q4")]), "parent", "Q9"),
        (classed("Q1", P127=[link("Q183")]), "owner", "Q183"),
        (classed("Q1", P127=[link("Q9")]), "owner", "Q9"),
        (classed("Q1"), "statutory", "Q183"),
        (classed("Q1", P127=[link("Q183", P582=EXPIRED)]), "owner", None),
        (company(P31=[link(SOE, P582=EXPIRED)]), "marked", None),
        (company(P31=[link(SOE, "deprecated")]), "marked", None),
        (company(P127=[link("Q8")]), "owner", None),
        (company(P127=[link("Q999")]), "owner", None),
        (company(P127=[link("Q9"), link("Q183")]), "owner", None),
        (company(P127=[link("Q7")]), "owner", None),
        (company(P1001=[link("Q8")]), "marked", None),
        (classed(MUNICIPAL), "marked", None),
        (classed(SOE, "Q111302220"), "marked", None),
        (classed("Q130285198", P127=[link("Q183")]), "owner", None),
        (company(P17=[link("Q7")]), "marked", None),
        (company(P576=[EXPIRED]), "marked", None),
        (classed("Q835400"), "marked", None),
        (classed("Q192350", P749=[link("Q183")]), "parent", None),
        (classed("Q811979", P127=[link("Q183")]), "owner", None),
        (classed("Q811979", BUSINESS, P127=[link("Q183")]), "owner", "Q183"),
        (classed("Q811979", P127=[link("Q183")], P1037=[link("Q5")]), "owner", "Q183"),
        (classed(PARTY), "party", "Q183"),
        (classed(PARTY, P361=[link("Q22")]), "party", "Q183"),
        (classed(PARTY, P361=[link("Q20")]), "party", None),
        (classed(PARTY, P749=[link("Q20")]), "party", None),
        (classed(PARTY, P361=[link("Q20")], P1001=[link("Q9")]), "party", "Q9"),
        (classed(PARTY, P131=[link("Q7")]), "party", None),
        (classed(PARTY, P17=[link("Q183"), link("Q7")]), "party", None),
        (classed(SPORTS, P749=[link("Q21")]), "sports", "Q183"),
        (classed(SPORTS, P131=[link("Q9")]), "sports", "Q183"),
    ],
    ids=[
        "marked-by-a-subclass",
        "owned-by-a-region-once",
        "under-a-regional-ministry",
        "owned-by-the-country",
        "owned-by-a-region",
        "statutory-without-a-link",
        "owned-no-more",
        "marked-no-more",
        "marker-deprecated",
        "owner-is-a-region-cadre-lacks",
        "owner-unknown",
        "owned-by-two-tiers",
        "owned-by-another-country",
        "jurisdiction-cadre-lacks",
        "municipal-without-a-town",
        "local-form-without-a-place",
        "form-needs-review",
        "in-another-country",
        "dissolved",
        "historical-form",
        "ministry",
        "structure",
        "company-running-a-structure",
        "structure-with-a-director",
        "party",
        "party-in-an-alliance",
        "party-branch",
        "party-under-a-party",
        "party-branch-with-a-region",
        "party-abroad",
        "party-of-two-countries",
        "federation-under-an-international-one",
        "federation-with-its-office-in-a-town",
    ],
)
def test_a_body_is_taken_only_where_its_territory_is_clear(
    item: Item, found_by: str, area: str | None
) -> None:
    assert country().place(item, {found_by}, OWNERS)[0] == area


def test_a_country_and_its_regions_own_a_body_at_the_national_tier() -> None:
    scope = country()
    region = scope.areas["Q9"].model_dump(mode="json") | {"level": "regional"}
    scope.areas["Q9"] = type(scope.areas["Q9"]).model_validate(region)
    owners = [link("Q183"), link("Q9")]
    assert scope.place(company(P127=owners), {"owner"}, {})[0] == "Q183"
    foreign = company(P127=[*owners, link("Q6")])
    assert scope.place(foreign, {"owner"}, OWNERS)[0] is None


@pytest.fixture
def styria() -> Country:
    """A country with a region and a town that have names."""
    areas = [territory("Q183", 1), territory("Q9", 2, 1), territory("Q10", 3, 1)]
    for area, label, level in zip(
        areas,
        ("Österreich", "Steiermark", "Graz"),
        ("national", "regional", "municipal"),
    ):
        area.label, area.level = label, type(area.level)(level)
    return Country.from_territories(
        "Q183", areas, {SOE: {SOE}, PARTY: {PARTY}}, date(2026, 1, 1)
    )


@pytest.mark.parametrize(
    "name, claims, area",
    [
        ("Liste Graz", {"P131": "Q10"}, "Q10"),
        ("Steirische Partei Steiermark", {"P131": "Q9"}, "Q9"),
        ("Freie Partei", {"P131": "Q10"}, None),
        ("Freie Partei Steiermark", {"P131": "Q10"}, None),
        ("Freie Partei", {"P131": "Q183"}, "Q183"),
        ("Freie Partei", {"P131": "Q10", "P1001": "Q183"}, "Q183"),
        ("Freie Partei Steiermark", {"P131": "Q10", "P1001": "Q9"}, "Q9"),
    ],
    ids=[
        "named-after-the-town",
        "named-after-the-region",
        "office-in-a-town",
        "regional-party-with-its-office-in-a-town",
        "located-in-the-country",
        "national-by-jurisdiction",
        "regional-by-jurisdiction",
    ],
)
def test_the_location_of_a_party_counts_only_if_it_is_in_its_name(
    styria: Country, name: str, claims: dict[str, str], area: str | None
) -> None:
    links = {p: [link(q)] for p, q in claims.items()}
    item = Item(
        "Q1", entity("Q1", name, P31=[link(PARTY)], P17=[link("Q183")], **links)
    )
    assert styria.place(item, {"party"}, {})[0] == area


@pytest.mark.parametrize(
    "name, kind, taken",
    [
        ("Steiermärkische Landesbahnen", SOE, False),
        ("Holding Graz", SOE, False),
        ("Grazing Board", SOE, True),
        ("Freie Partei Steiermark", PARTY, False),
        ("Partei Graz", PARTY, True),
        ("Österreichische Bahnen", SOE, True),
    ],
    ids=[
        "adjective-of-a-region",
        "town",
        "word-that-begins-like-a-town",
        "party-named-after-a-region",
        "party-named-like-a-town",
        "region-named-like-the-country",
    ],
)
def test_a_place_in_the_name_rules_out_the_country_as_a_fallback(
    styria: Country, name: str, kind: str, taken: bool
) -> None:
    item = Item("Q1", entity("Q1", name, P31=[link(kind)], P17=[link("Q183")]))
    found_by = {"marked"} if kind == SOE else {"party"}
    assert (styria.place(item, found_by, {})[0] is not None) == taken


def test_either_name_of_a_kingdom_is_the_country() -> None:
    nl = territory("Q55", 1)
    nl.records.extend(territory("Q29999", 1).records)
    scope = Country.from_territories("Q55", [nl], {SOE: {SOE}}, date(2026, 1, 1))
    for names in [["Q55"], ["Q29999"], ["Q29999", "Q55"]]:
        item = company(P17=[link(q) for q in names])
        assert scope.place(item, {"marked"}, {})[0] == "Q55"


def found(**row: str) -> Response:
    uri = "http://www.wikidata.org/entity/"
    row = {k: {"type": "uri", "value": uri + v} for k, v in row.items()}  # type: ignore[misc]
    return Response(200, json={"results": {"bindings": [row]}})


def test_a_failed_search_is_named_and_leaves_the_others(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("pepkit.requests.time.sleep", lambda delay: None)

    def answer(request: Request) -> Response:
        query = request.url.params["query"]
        if PARTY in query:
            return Response(400, text="bad query")
        if "P749" in query:
            return found(item="Q11", country="Q183")
        return found(item="Q10", country="Q183")

    with Cache("sqlite://") as cache, Client(transport=MockTransport(answer)) as http:
        live, dump = SparqlClient(cache, http), SparqlClient(cache, http, QLEVER)
        candidates, failed = discover(live, dump, timedelta(days=1))
    assert failed == ["party"]
    assert candidates["Q183"]["Q11"] == {"parent"}
    assert candidates["Q183"]["Q10"] >= {"marked", "owner", "sports"}


@pytest.mark.parametrize("refresh", [False, True])
def test_a_new_body_has_no_type_and_a_known_one_keeps_what_cadre_decided(
    tmp_path: Path, refresh: bool
) -> None:
    writes: dict[str, Row] = {}

    def cadre(request: Request) -> Response:
        path = request.url.path.split("/api/1/")[-1]
        if request.method == "PATCH":
            writes[path] = json.loads(request.content)
            return Response(201, json={"id": 9, "facts": {}})
        if path.startswith("territories/"):
            detail: dict[str, Any] = territory("Q183", 1).model_dump(mode="json") | {
                "facts": {}
            }
            return Response(200, json=detail)
        if path.endswith("/_reconcile") or path == "bodies":
            return Response(
                200, json={"results": [], "total": 0, "offset": 0, "limit": 8}
            )
        return Response(404, json={"detail": "no record"})

    items = {
        q: entity(q, name, P31=[link(SOE)], P17=[link("Q183")])
        for q, name in (("Q100", "New"), ("Q101", "Known"))
    }
    with (
        Cache(f"sqlite:///{tmp_path / 'cache.db'}") as cache,
        Inference(cache, concurrency=1, model=NAMER) as llm,
        Client(transport=MockTransport(lambda request: found())) as http,
        CadreClient(transport=MockTransport(cadre)) as client,
    ):
        cache.put_items(items)
        api = Session(client, WikidataClient(cache, http), SparqlClient(cache, http), 1)
        counts = run(
            api,
            Resolver(client, llm, "test", SOURCE),
            "de",
            country(),
            {q: {"marked"} for q in items},
            {"Q101": 5},
            True,
            StringIO(),
            refresh=refresh,
        )
    assert counts == {"create": 1, "update" if refresh else "known": 1}
    assert "body_type_code" not in writes["bodies/r/wikidata/Q100"]
    assert writes["bodies/r/wikidata/Q100"]["label"] == "New"
    known = writes.get("bodies/r/wikidata/Q101")
    assert (known is not None) == refresh
    assert not {"body_type_code", "territory", "label"} & (known or {}).keys()


def test_every_reviewed_class_has_a_use() -> None:
    assert set(reviewed_classes()) == {"drop", "review", "local", "structure"}
