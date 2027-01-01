"""A country's Wikidata positions enter cadre in the organisation they sit in."""

import csv
import json
from datetime import timedelta
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from cadet import CadreClient, RecordRef
from httpx2 import Client, MockTransport, Request, Response
from pepkit import Cache
from pepkit.llm import Inference
from pepkit.resolve import Resolver
from pepkit.wikidata import Item, SparqlClient, WikidataClient
from pepkit.wikidata.diplomacy import Accreditation, Diplomacy
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from rdflib import Graph

from jobs.wd_positions import SOURCE, body_target, body_territory, discover, run
from jobs.wd_positions.classes import classifier
from tests.factories import BASE, Row, claim, entity, link, territory

ORG = {"P159": [link("Q64")]}
ITEMS = {
    "Q10": entity(
        "Q10", "Minister", P17=[link("Q183")], P2389=[link("Q20")], P279=[link("Q61")]
    ),
    "Q11": entity("Q11", "Grand Cross", P17=[link("Q183")], P361=[link("Q21")]),
    "Q12": entity("Q12", "Elector", P17=[link("Q999")]),
    "Q13": entity("Q13", "Chancellor", P17=[link("Q183")], P2389=[link("Q183")]),
    "Q14": entity("Q14", "Mayor", P17=[link("Q183")], P279=[link("Q62")]),
    "Q183": entity("Q183", "Germany", **ORG),
    "Q20": entity("Q20", "Ministry", **ORG),
    "Q21": entity("Q21", "Order of Merit"),
    "Q22": entity("Q22", "Lübeck", P159=[link("Q22")], P1082=[claim({"amount": "+1"})]),
    "Q23": entity("Q23", "Navy", P749=[link("Q24")]),
    "Q30": entity("Q30", "Ambassador", P17=[link("Q38")], P2389=[link("Q40")]),
    "Q31": entity("Q31", "Ambassador to all", P17=[link("Q38")], P279=[link("Q51")]),
    "Q32": entity("Q32", "Ambassador of someone", P17=[link("Q183")]),
    "Q33": entity("Q33", "Envoy", P279=[link("Q52")], P2389=[link("Q41")]),
    "Q34": entity("Q34", "Envoy since the empire", P279=[link("Q53")]),
    "Q40": entity("Q40", "Embassy", P17=[link("Q38")], **ORG),
    "Q41": entity("Q41", "Their embassy", P17=[link("Q38")], **ORG),
}
GERMANY, ITALY = frozenset({"Q183"}), frozenset({"Q38"})
DIPLOMACY = Diplomacy(
    sent_by={"Q51": {"Q183"}, "Q52": {"Q183"}, "Q53": {"Q183", "Q999"}},
    sent_to={"Q51": {"Q38", "Q142"}},
    posts={"Q32"},
    missions={
        "Q40": Accreditation(GERMANY, ITALY),
        "Q41": Accreditation(senders=ITALY),
    },
)


CLASSIFY = classifier(
    {
        "Q60": None,
        "Q61": "government.minister",
        "Q62": "government.head",
        "Q63": "legislature.member",
        "Q64": "government.deputy_head",
        "Q65": "court.judge_apex",
    },
    {
        "Q60": {"Q60"},
        "Q61": {"Q61", "Q60"},
        "Q62": {"Q62", "Q60"},
        "Q63": {"Q63"},
        "Q64": {"Q64", "Q62", "Q60"},
        "Q65": {"Q65"},
        "Q70": {"Q61", "Q60"},
    },
)


def item(**claims: list[Row]) -> Item:
    return Item("Q1", entity("Q1", "Office", **claims))


@pytest.mark.parametrize(
    "office, body",
    [
        (item(P2389=[link("Q20")]), "Q20"),
        (item(P361=[link("Q23")]), "Q23"),
        (item(P2389=[link("Q20")], P361=[link("Q23")]), "Q20"),
        (item(P361=[link("Q21")]), None),
        (item(P2389=[link("Q22")]), None),
        (item(P2389=[link("Q20"), link("Q23")]), None),
        (item(P361=[link("Q10")]), None),
    ],
    ids=[
        "directed-organisation",
        "part-of-organisation",
        "directed-before-part-of",
        "order-is-no-organisation",
        "town-is-no-organisation",
        "two-organisations-are-ambiguous",
        "office-is-no-organisation",
    ],
)
def test_body_is_the_one_organisation_an_office_sits_in(
    office: Item, body: str | None
) -> None:
    targets = {q: Item(q, ITEMS[q]) for q in ("Q10", "Q20", "Q21", "Q22", "Q23")}
    assert body_target(office, targets, {"Q10"}) == body


@pytest.mark.parametrize(
    "name, classes, code",
    [
        ("Minister of Health", ["Q61"], "government.minister"),
        ("Minister of Health", ["Q70", "Q99"], "government.minister"),
        ("Deputy Prime Minister", ["Q62", "Q64"], "government.deputy_head"),
        ("Minister", ["Q60"], None),
        ("Mayor and councillor", ["Q62", "Q63"], None),
        ("Deputy Minister of Health", ["Q61"], None),
        ("Speaker of the House", ["Q63"], None),
        ("président du conseil départemental", ["Q63"], None),
        ("President of the Supreme Court", ["Q65"], None),
        ("Chief Archivist", ["Q99"], None),
    ],
    ids=[
        "own-class",
        "class-above",
        "most-specific-class",
        "class-without-a-type",
        "classes-disagree",
        "named-a-deputy",
        "named-a-chamber-leader",
        "named-a-chamber-leader-in-french",
        "named-a-court-leader",
        "unknown-class",
    ],
)
def test_a_position_is_typed_only_where_its_classes_and_name_agree(
    name: str, classes: list[str], code: str | None
) -> None:
    office = Item("Q1", entity("Q1", name, P279=[link(q) for q in classes]))
    assert CLASSIFY(office) == code


@pytest.mark.parametrize(
    "body, expected",
    [
        (item(), "Q142"),
        (item(P17=[link("Q142")]), "Q142"),
        (item(P17=[link("Q38")]), None),
        (item(P1001=[link("Q38")], P17=[link("Q142")]), "Q142"),
        (item(P1001=[link("Q3207")], P17=[link("Q142")]), "Q3207"),
        (item(P1001=[link("Q3207"), link("Q12517")]), "Q142"),
        (item(P17=[link("Q999")]), "Q142"),
    ],
    ids=[
        "names-no-place",
        "same-country",
        "another-country",
        "embassy-names-host-and-sender",
        "narrower-jurisdiction",
        "several-narrower-ones",
        "place-cadre-lacks",
    ],
)
def test_a_new_body_lies_in_the_territory_of_the_office_or_within_it(
    body: Item, expected: str | None
) -> None:
    chains = {"Q142": [1], "Q38": [2], "Q3207": [3, 1], "Q12517": [4, 1]}
    office = RecordRef(namespace="wikidata", key="Q142")
    found = body_territory(body, office, lambda qid: chains.get(qid, []))
    assert (found.key if found else None) == expected


PREFIXES = """
PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
"""


@pytest.mark.parametrize(
    "claims, held, listed",
    [
        ("wdt:P17 wd:Q1410", True, True),
        ("wdt:P17 wd:Q1410", False, False),
        ("wdt:P17 wd:Q145 ; wdt:P1001 wd:Q1410", True, True),
        ("wdt:P1001 wd:Q9", True, True),
        ("wdt:P17 wd:Q145 ; wdt:P1001 wd:Q9", True, False),
        ("wdt:P17 wd:Q145", True, False),
    ],
    ids=[
        "names-the-country",
        "held-by-no-one",
        "names-the-sovereign-state-but-has-jurisdiction-here",
        "jurisdiction-over-a-place-in-the-country",
        "names-another-country-for-a-place-in-this-one",
        "names-another-country",
    ],
)
def test_the_held_positions_of_a_country_or_with_jurisdiction_over_it_are_listed(
    claims: str, held: bool, listed: bool
) -> None:
    triples = f"wd:Q1 wdt:P31 wd:Q4164871 ; {claims} . wd:Q9 wdt:P17 wd:Q1410 ."
    if held:
        triples += " wd:Q2 wdt:P39 wd:Q1 ."
    graph = Graph().parse(data=PREFIXES + triples, format="turtle")

    def answer(request: Request) -> Response:
        rows = graph.query(PREFIXES + request.url.params["query"])
        return Response(200, content=rows.serialize(format="json"))

    with Cache("sqlite://") as cache, Client(transport=MockTransport(answer)) as http:
        found = discover(SparqlClient(cache, http), "Q1410", timedelta(0))
    assert found == (["Q1"] if listed else [])


class Cadre:
    """A server that knows Germany, Italy and France, and perhaps a minister without a QID."""

    def __init__(self, held: Row | None = None) -> None:
        self.held = held
        self.writes: list[tuple[str, Row]] = []

    def __call__(self, request: Request) -> Response:
        path = request.url.path.removeprefix("/api/1/")
        if request.method == "PATCH":
            self.writes.append((path, json.loads(request.content)))
            return Response(201, json={"id": len(self.writes), "facts": {}})
        if path in ("territories/r/wikidata/Q183", "territories/1"):
            detail: dict[str, Any] = territory("Q183", 1).model_dump(mode="json") | {
                "facts": {}
            }
            return Response(200, json=detail)
        if path == "territories/r/wikidata/Q142":
            detail = territory("Q142", 3).model_dump(mode="json") | {"facts": {}}
            return Response(200, json=detail)
        if path in ("territories/r/wikidata/Q38", "territories/2"):
            detail = territory("Q38", 2).model_dump(mode="json") | {"facts": {}}
            return Response(200, json=detail)
        if path.endswith("/_reconcile"):
            hits = [self.held] if self.held and path.startswith("positions") else []
            rows = [{k: v for k, v in h.items() if k != "facts"} for h in hits]
            rows = [{**row, "score": 1.0} for row in rows]
            page = {"results": rows, "total": len(rows), "limit": 8, "offset": 0}
            return Response(200, json=page)
        if path == "bodies":
            empty = {"results": [], "total": 0, "limit": 50, "offset": 0}
            return Response(200, json=empty)
        if self.held and path == f"positions/{self.held['id']}":
            return Response(200, json=self.held)
        return Response(404, json={"detail": path})


def upload(
    path: Path,
    server: Cadre,
    offices: list[str],
    write: bool,
    answer: Row | None = None,
) -> dict[str, dict[str, str]]:
    """Run the job for some offices, and return its report by QID."""

    def wikidata(request: Request) -> Response:
        keys = request.url.params["ids"].split("|")
        return Response(200, json={"entities": {k: ITEMS[k] for k in keys}})

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        assert answer is not None, "asked about offices that cadre has nothing like"
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, answer)])

    out = StringIO()
    with (
        Cache(f"sqlite:///{path / 'cache.db'}") as cache,
        Client(transport=MockTransport(wikidata)) as http,
        CadreClient(transport=MockTransport(server)) as client,
        Inference(cache, model=FunctionModel(respond)) as llm,
    ):
        wd = WikidataClient(cache, http)
        resolver = Resolver(client, llm, "test", SOURCE)
        run(
            client,
            wd,
            resolver,
            1,
            offices,
            set(offices),
            DIPLOMACY,
            CLASSIFY,
            lambda item: "Q62" in item.qids("P279"),
            write,
            out,
        )
    return {r["qid"]: r for r in csv.DictReader(StringIO(out.getvalue()))}


@pytest.mark.parametrize("write", [True, False], ids=["write", "dry-run"])
def test_positions_are_created_in_their_territory_with_untyped_bodies(
    write: bool, tmp_path: Path
) -> None:
    server = Cadre()
    rows = upload(tmp_path, server, ["Q10", "Q11", "Q12", "Q13", "Q14"], write)
    writes = server.writes
    assert rows["Q10"]["body_action"] == "create"
    assert rows["Q11"]["body"] == ""
    assert rows["Q13"]["body"] == ""
    assert rows["Q12"]["decision"] == "skip: unresolved P17 territory Q999"
    nowhere = "skip: local office that names no local jurisdiction"
    assert rows["Q14"]["decision"] == nowhere
    if not write:
        assert writes == []
        return
    assert [path for path, _ in writes] == [
        "bodies/r/wikidata/Q20",
        "positions/r/wikidata/Q10",
        "positions/r/wikidata/Q11",
        "positions/r/wikidata/Q13",
    ]
    body, minister = writes[0][1], writes[1][1]
    assert body["territory"] == {"namespace": "ep", "key": "1"}
    assert "body_type_code" not in body
    assert minister["body"] == {"namespace": "wikidata", "key": "Q20"}
    assert minister["position_type_code"] == "government.minister"
    assert "position_type_code" not in writes[2][1]
    assert (rows["Q10"]["type"], rows["Q11"]["type"]) == ("government.minister", "")


def test_diplomats_and_missions_are_filed_under_the_sending_state(
    tmp_path: Path,
) -> None:
    server = Cadre()
    rows = upload(tmp_path, server, ["Q30", "Q31", "Q32", "Q33", "Q34"], True)
    italy = {"namespace": "wikidata", "key": "Q38"}
    writes = dict(server.writes)
    assert writes.keys() == {
        "bodies/r/wikidata/Q40",
        "positions/r/wikidata/Q30",
        "positions/r/wikidata/Q34",
    }
    assert "receiving_territory" not in writes["positions/r/wikidata/Q34"]
    embassy = writes["bodies/r/wikidata/Q40"]
    assert embassy["territory"] == {"namespace": "ep", "key": "1"}
    ambassador = writes["positions/r/wikidata/Q30"]
    assert ambassador["territory"] == {"namespace": "wikidata", "key": "Q183"}
    assert embassy["receiving_territory"] == italy
    assert ambassador["receiving_territory"] == italy
    assert rows["Q30"]["receiving_territory"] == "Q38"
    assert {q: rows[q]["decision"] for q in ("Q31", "Q32", "Q33")} == {
        "Q31": "skip: accredited to several territories",
        "Q32": "skip: unknown sending state",
        "Q33": "skip: conflicting sending state",
    }


@pytest.mark.parametrize(
    "confidence, decision, likely",
    [("high", "match", ""), ("medium", "create", "7: Minister of State")],
    ids=["certain", "doubt"],
)
def test_a_certain_match_gains_the_qid_and_keeps_what_cadre_says(
    confidence: str, decision: str, likely: str, tmp_path: Path
) -> None:
    held: Row = {
        **BASE,
        "id": 7,
        "label": "Minister of State",
        "position_type_code": None,
        "territory_id": 1,
        "receiving_territory_id": None,
        "body_id": None,
        "facts": {},
    }
    answer = {
        "mentions": [1],
        "candidate": "7",
        "confidence": confidence,
        "likely": [],
        "names": [],
        "reason": "r",
    }
    server = Cadre(held)
    rows = upload(tmp_path, server, ["Q10"], True, {"groups": [answer]})
    assert (rows["Q10"]["decision"], rows["Q10"]["likely"]) == (decision, likely)
    (path, data) = server.writes[-1]
    assert path == "positions/r/wikidata/Q10"
    assert "wikidataId" in data["facts"]
    same = {"namespace": "ep", "key": "7"}
    assert (same in data["same_as"]) == (decision == "match")
    assert ("territory" in data) == (decision == "create")
    assert ("position_type_code" in data) == (decision == "create")
    assert "label" not in data
    assert data["body"] == {"namespace": "wikidata", "key": "Q20"}
