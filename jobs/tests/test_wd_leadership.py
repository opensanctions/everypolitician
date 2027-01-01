import csv
import json
from io import StringIO
from pathlib import Path
from unittest.mock import Mock

import pytest
from cadet import CadreClient
from httpx2 import Client, MockTransport, Request, Response
from pepkit import Cache
from pepkit.cadre.publish import (
    Publisher,
    namespace,
    prepare,
    prepare_term,
    review_dates,
)
from pepkit.cadre.report import Report, publish_bodies
from pepkit.cadre.session import Session
from pepkit.llm import Inference
from pepkit.refdata import refdata_path
from pepkit.wikidata import Claim, Item, SparqlClient, WikidataClient
from pepkit.wikidata.positions import GivenName, vocabulary
from pepkit.wikidata.tenures import Body, collect, compare, same_office

from jobs import wd_io, wd_leaders
from tests.factories import (
    BASE,
    NAMER,
    TIMES,
    Row,
    cited,
    company,
    country,
    entity,
    link,
    term,
    when,
)

PARTY = vocabulary("party")
LEADER = PARTY.roles.generic["Q1553195"]


def test_registry_scope_and_heads() -> None:
    client, wd = Mock(), Mock()
    wd.fetch_items.return_value = {
        "Q8880": Item("Q8880", entity("Q8880", "Commission", P17=[link("Q31")]))
    }
    report = Report("eu", StringIO())
    api = Session(client, wd, Mock(), 1)
    job, bodies = wd_io.discover(api, report, set())
    assert job.territory_namespace == "rigour"
    body = bodies["Q8880"]
    assert body.area == "eu"
    assert body.roles.offices["Q8882"] == body.roles.seats["P488"]
    assert job.alignments.get(body.roles.seats["P3975"].key) == "io.senior_official"
    with pytest.raises(ValueError):
        wd_io.discover(api, report, {"Q1065"})


def test_empty_party_is_reported_only() -> None:
    client, wd, service = Mock(), Mock(), Mock()
    service.batches.return_value = []
    wd.fetch_items.return_value = {}
    report = Report("de", StringIO())
    body = Body(company(), "Q183", PARTY.roles)
    publish_bodies(
        client,
        wd,
        service,
        Mock(),
        {"Q100": body},
        report,
        1,
        True,
        require_holder=True,
        llm=Mock(ask_all=Mock(return_value=iter([]))),
        model="test",
    )
    assert report.counts == {"review": 1}
    client.write.assert_not_called()


def test_conflicting_dates_are_reviewed() -> None:
    body = Body(company(), "Q183", PARTY.roles)
    holder = Item("Q5", entity("Q5", "Person", P31=[link("Q5")]))
    for key, end in [("seat", "2016-12-31"), ("role", "2017-01-01")]:
        claim = Claim(term(key, "Q5", P580=when("2007-01-01"), P582=when(end)))
        body.add(LEADER, body.item, claim, holder, prop="P488")
    office = body.offices[LEADER]
    review_dates(body, office)
    assert len(office.terms) == 2
    assert body.issues == [
        ("Q100-seat Q100-role", "inconsistent term dates for leader")
    ]


@pytest.mark.parametrize(
    ("a", "b", "reason"),
    [
        (
            ("2020-05-01", "2021-06-01"),
            ("2020-05-01", "2021-06-02"),
            "inconsistent term dates",
        ),
        (("2020-05-01", ""), ("2020-05-01", "2021-06-02"), "corroborating evidence"),
        (("2020-05-01", ""), ("2020", ""), "imprecise evidence"),
        (("2020-05-01", ""), ("", ""), "undated evidence"),
        (("2020-05-01", "2020-12-01"), ("2021-01-01", ""), "separate service"),
        (
            ("2010-01-01", "2025-01-01"),
            ("2020-01-01", "2021-01-01"),
            "overlapping service",
        ),
    ],
)
def test_evidence_comparisons(
    a: tuple[str, str], b: tuple[str, str], reason: str
) -> None:
    body = Body(company(), "Q183", PARTY.roles)
    holder = Item("Q5", entity("Q5", "Person", P31=[link("Q5")]))
    for key, dates in [("a", a), ("b", b)]:
        qualifiers = {
            p: when(d if len(d) > 4 else d + "-01-01", 11 if len(d) > 4 else 9)
            for p, d in zip(("P580", "P582"), dates)
            if d
        }
        body.add(
            LEADER,
            body.item,
            Claim(term(key, "Q5", "normal", **qualifiers)),
            holder,
            prop="P488",
        )
    x, y = body.offices[LEADER].terms
    assert compare(x, y) == compare(y, x) == reason


CHAIR = PARTY.roles.seats["P488"]


def two_roles(
    leaders: list[tuple[str, str, str]], chairs: list[tuple[str, str, str]]
) -> Body:
    """Return a party with terms of a leader and a chair, as holder, start and end."""
    body = Body(company(), "Q183", PARTY.roles)
    for role, prop, terms in ((LEADER, "P39", leaders), (CHAIR, "P488", chairs)):
        for n, (qid, *dates) in enumerate(terms):
            limits = {
                p: when(f"{d}-01-01"[:10], {4: 9, 7: 10}.get(len(d), 11))
                for p, d in zip(("P580", "P582"), dates)
                if d
            }
            holder = Item(qid, entity(qid, qid, P31=[link("Q5")]))
            claim = Claim(term(f"{role.key}{n}", qid, "normal", **limits))
            body.add(role, body.item, claim, holder, prop=prop)
    return body


@pytest.mark.parametrize(
    "leaders, chairs, same",
    [
        ([("Q5", "2012-10-14", "")], [("Q5", "2012-10-15", "")], True),
        ([("Q5", "", "2023")], [("Q5", "2018-11-24", "2023-06-03")], True),
        (
            [("Q5", "2017", "2021"), ("Q6", "2008", "2016")],
            [("Q5", "2017", "2021"), ("Q7", "2016-05", "2017")],
            True,
        ),
        ([("Q5", "2017", "2021")], [("Q6", "2022", "")], False),
        ([("Q5", "2017", "2021")], [("Q5", "2010", "2016")], False),
        ([("Q5", "", "")], [("Q5", "2010", "2016")], False),
        (
            [("Q5", "2017", "2021")],
            [("Q5", "2017", "2021"), ("Q6", "2018", "2020")],
            False,
        ),
        ([("Q5", "2017", "")], [("Q5", "2017", ""), ("Q6", "2022", "")], False),
    ],
    ids=[
        "days-apart",
        "one-end-known",
        "successors",
        "nobody-held-both",
        "one-after-the-other",
        "undated",
        "separate-chair",
        "separate-chair-today",
    ],
)
def test_leader_and_chair_are_one_office_if_they_share_a_term_and_never_differ(
    leaders: list[tuple[str, str, str]],
    chairs: list[tuple[str, str, str]],
    same: bool,
) -> None:
    offices = two_roles(leaders, chairs).offices
    assert same_office(offices[CHAIR], offices[LEADER]) == same


def test_reviewed_organisations_have_the_scope_of_the_register() -> None:
    with refdata_path("intl_orgs.csv").open(encoding="utf-8") as f:
        scopes = {r["qid"]: r["scope"] for r in csv.DictReader(f)}
    for q, org in vocabulary("io").bodies.items():
        assert scopes[q] == org.scope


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


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pepkit.requests.time.sleep", lambda delay: None)


class Cadre:
    """A server that holds one body of a given type and records what is written."""

    def __init__(self, body_type: str | None, *held: str) -> None:
        self.body_type = body_type
        # The statements that each of its positions in the body came from.
        self.positions = [
            {
                **BASE,
                "id": n,
                "territory_id": 1,
                "receiving_territory_id": None,
                "body_id": 1,
                "position_type_code": None,
                "records": [{**TIMES, "namespace": ns, "key": key}],
            }
            for n, (ns, _, key) in enumerate((h.partition("/") for h in held), 10)
        ]
        self.writes: dict[str, Row] = {}

    def __call__(self, request: Request) -> Response:
        path = request.url.path.split("/api/1/")[-1]
        if request.method == "PATCH":
            self.writes[path] = json.loads(request.content)
            return Response(201, json={"id": 1, "facts": {}})
        if path == "bodies/r/wikidata/Q100":
            return Response(
                200,
                json={
                    **BASE,
                    "id": 1,
                    "territory_id": 1,
                    "receiving_territory_id": None,
                    "body_type_code": self.body_type,
                    "parent_id": None,
                    "facts": {},
                },
            )
        if path == "positions":
            held = self.positions
            page = {"results": held, "total": len(held), "offset": 0, "limit": 100}
            return Response(200, json=page)
        for position in self.positions:
            if path == f"positions/{position['id']}":
                return Response(200, json={**position, "facts": {}})
        return Response(404, json={"detail": "no record"})


def publish(path: Path, cadre: Cadre, kind: str, *items: Row) -> Report:
    """Import the leaders of body Q100, the first item, from Wikidata."""
    report = Report("de", StringIO())
    with (
        Cache(f"sqlite:///{path / 'cache.db'}") as cache,
        Inference(cache, concurrency=1, model=NAMER) as llm,
        Client(transport=MockTransport(lambda request: rows())) as http,
        CadreClient(transport=MockTransport(cadre)) as client,
    ):
        cache.put_items({item["id"]: item for item in items})
        publish_bodies(
            client,
            WikidataClient(cache, http),
            SparqlClient(cache, http),
            wd_leaders.publisher(kind, country().areas),
            {"Q100": Body(Item("Q100", items[0]), "Q183", vocabulary(kind).roles)},
            report,
            1,
            True,
            require_holder=True,
            llm=llm,
            model="test",
        )
    return report


PEOPLE = [entity(q, q, P31=[link("Q5")]) for q in ("Q200", "Q201")]


@pytest.mark.parametrize("held, writes", [("soe", 3), ("agency", 0), (None, 0)])
def test_only_a_body_of_a_confirmed_type_gets_positions(
    quick: None, tmp_path: Path, held: str | None, writes: int
) -> None:
    cadre = Cadre(held)
    publish(tmp_path, cadre, "soe", company(P169=[term("ceo", "Q200")]).data, *PEOPLE)
    assert len(cadre.writes) == writes
    assert not any(path.startswith("bodies/") for path in cadre.writes)


@pytest.mark.parametrize(
    "kind, claims, types",
    [
        ("soe", {"P169": "Q200"}, {"soe.head"}),
        ("soe", {"P1037": "Q200"}, {"soe.head"}),
        ("soe", {"P1037": "Q200", "P169": "Q201"}, {"soe.head", None}),
        ("soe", {"P488": "Q200"}, {"soe.chair"}),
        ("soe", {"P3975": "Q200"}, {None}),
        ("sports", {"P488": "Q200"}, {"sports.head"}),
        ("sports", {"P169": "Q200"}, {None}),
        ("sports", {"P3320": "Q200"}, {"sports.board_member"}),
        ("party", {"P488": "Q200"}, {None}),
    ],
    ids=[
        "chief-executive-heads",
        "director-heads",
        "director-beside-a-chief-executive-is-open",
        "chair",
        "secretary-general-is-open",
        "federation-president-heads",
        "federation-chief-executive-is-open",
        "federation-board",
        "party-chair-is-open",
    ],
)
def test_a_role_is_typed_only_where_it_leaves_no_doubt(
    quick: None,
    tmp_path: Path,
    kind: str,
    claims: dict[str, str],
    types: set[str | None],
) -> None:
    cadre = Cadre(kind)
    held = {prop: [term(prop, qid)] for prop, qid in claims.items()}
    publish(tmp_path, cadre, kind, company(**held).data, *PEOPLE)
    positions = [w for p, w in cadre.writes.items() if p.startswith("positions/")]
    assert {p.get("position_type_code") for p in positions} == types


def test_statements_about_one_office_share_a_position(
    quick: None, tmp_path: Path
) -> None:
    board = [
        cited(
            term(
                "first",
                "Q200",
                P580=when("1998-06-00", 10),
                P582=when("2001-00-00", 9),
            ),
            "https://example.org/roster",
        ),
        term("second", "Q200", "preferred"),
        term("third", "Q201"),
        term("old", "Q202", "deprecated"),
        term("unknown", "Q200", P2868=link("Q999")),
    ]
    cadre = Cadre("soe")
    report = publish(tmp_path, cadre, "soe", company(P3320=board).data, *PEOPLE)
    office = cadre.writes["positions/r/wikidata-soe-seat/Q100-first"]
    assert office["body"] == {"namespace": "wikidata", "key": "Q100"}
    assert office["facts"]["name"][0]["value"] == "Member of the Board of Example"
    assert {r["key"] for r in office["same_as"]} == {"Q100-second", "Q100-third"}
    facts = cadre.writes["tenures/r/wikidata-soe-seat/Q100-first"]["facts"]
    assert facts["startDate"][0]["value"] == "1998-06"
    assert facts["endDate"][0]["source_url"] == "https://example.org/roster"
    assert report.counts["review"] == 2


@pytest.mark.parametrize(
    "held, positions",
    [
        ([], 1),
        (["wikidata-p39/Q200-own"], 1),
        (["wikidata-p39/Q200-own", "wikidata-party-seat/Q100-seat"], 2),
    ],
    ids=["new", "one-in-cadre", "two-in-cadre"],
)
def test_a_party_leader_called_its_chair_is_one_position_unless_cadre_has_two(
    quick: None, tmp_path: Path, held: list[str], positions: int
) -> None:
    since = when("2012-10-14")
    own = {
        "id": "Q200$own",
        **link("Q1553195", P2389=link("Q100"), P580=since),
    }
    leader = entity("Q200", "Leader", P31=[link("Q5")], P39=[own])
    party = company(P488=[term("seat", "Q200", P580=since)]).data
    cadre = Cadre("party", *held)
    report = publish(tmp_path, cadre, "party", party, leader)
    assert report.counts["position"] == positions
    written = {w["position"]["key"] for p, w in cadre.writes.items() if "tenures" in p}
    assert len(written) == positions


def test_statements_are_filed_by_the_property_they_come_from() -> None:
    assert namespace("P1308", "fallback") == "wikidata-p1308"
    assert namespace("P39", "fallback") == "wikidata-p39"
    assert namespace("P108", "fallback") == "wikidata-org-role"


def test_corrected_dates_inside_a_fold_are_visible() -> None:
    body = Body(company(), "Q183", PARTY.roles)
    holder = Item("Q5", entity("Q5", "Person", P31=[link("Q5")]))
    for key, end in [("seat", "2019-11-30"), ("source", "2019-12-01")]:
        claim = Claim(term(key, "Q5", P580=when("2014-12-01"), P582=when(end)))
        body.add(LEADER, body.item, claim, holder, prop="P488")
    source = body.offices[LEADER].terms[0]
    client = Mock()
    old = client.get_tenure.return_value
    old.id, old.person_id, old.position_id = 33, 1, 2
    stored = Mock(
        value="2019-12-01", key="Q100-source", namespace="wikidata-party-seat"
    )
    stored.rank.value = "web"
    old.facts = {"endDate": [stored]}
    job = Publisher(
        "wd_party", "party", "wikidata-party-seat", {}, alignments=PARTY.alignments
    )
    write = prepare_term(
        client, job, source, Mock(existing=1), Mock(existing=2), {}, body
    )
    assert write.existing == 33
    assert "conflicting endDate inside tenure 33" in body.issues[0][1]


def test_turnover_and_dedicated_office(quick: None) -> None:
    anchor = {"namespace": "wikidata-soe-seat", "key": "Q100-original"}
    old = {
        **BASE,
        "id": 2,
        "territory_id": 1,
        "receiving_territory_id": None,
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
                    "receiving_territory_id": None,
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
                vocabulary("soe").roles,
            )
            collect(wd, SparqlClient(cache, http), {"Q100": body})
            for office in body.offices.values():
                if not office.item:
                    office.name = GivenName("Chief Executive of Example", "", "")
            plan = prepare(
                client,
                wd,
                Publisher(
                    "wd_soe",
                    "soe",
                    "wikidata-soe-seat",
                    country().areas,
                    alignments=vocabulary("soe").alignments,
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
