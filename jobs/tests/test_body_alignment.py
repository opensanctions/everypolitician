"""Bodies in cadre get a type only from a certain answer, on what Wikidata says of them."""

import csv
import json
from datetime import date
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from cadet import CadreClient
from httpx2 import Client, MockTransport, Request, Response
from pepkit import Cache
from pepkit.cadre.session import Session
from pepkit.llm import Inference
from pepkit.resolve import Aligner
from pepkit.wikidata import Item, SparqlClient, WikidataClient
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from jobs.body_alignment import evidence, read_gold, run_align
from tests.factories import BASE, NOW, TIMES, Row, claim, entity, link, territory, when

TODAY = date(2026, 1, 1)


def body(id: int, qid: str, body_type: str | None = None) -> Row:
    return {
        **BASE,
        "id": id,
        "label": qid,
        "territory_id": 1,
        "receiving_territory_id": None,
        "body_type_code": body_type,
        "parent_id": None,
        "records": [{**TIMES, "namespace": "wikidata", "key": qid}],
    }


class Cadre:
    """A server with two untyped bodies, a firm and a municipality."""

    def __init__(self) -> None:
        self.bodies = {1: body(1, "Q100"), 2: body(2, "Q101")}
        self.types: dict[str, str] = {}

    def __call__(self, request: Request) -> Response:
        path = request.url.path.split("/api/1/")[-1]
        id = path.rsplit("/", 1)[-1]
        if request.method == "PATCH":
            self.types[id] = json.loads(request.content)["body_type_code"]
            return Response(200, json={"id": int(id), "facts": {}})
        if path == "bodies":
            return page(*self.bodies.values())
        if path.startswith("bodies/"):
            return Response(200, json={**self.bodies[int(id)], "facts": {}})
        if path.startswith("territories/"):
            detail: dict[str, Any] = territory("Q183", 1).model_dump(mode="json")
            return Response(200, json={**detail, "facts": {}})
        if path == "body-types":
            kind: Row = {"code": "soe", "label": "SOE", "description": None}
            return page(
                {**TIMES, **kind, "examples": [], "topics": [], "changed_at": NOW}
            )
        return page()


def page(*results: Row) -> Response:
    found = {"results": results, "total": len(results), "offset": 0, "limit": 100}
    return Response(200, json=found)


def answer(confidence: str) -> FunctionModel:
    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        choice = {"code": "soe", "confidence": confidence, "reason": "r"}
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, choice)])

    return FunctionModel(respond)


def unused(request: Request) -> Response:
    raise AssertionError(f"Unexpected request: {request.url}")


@pytest.mark.parametrize(
    "confidence, write, types",
    [
        ("high", True, {"1": "soe"}),
        ("high", False, {}),
        ("medium", True, {}),
    ],
    ids=["certain", "dry-run", "doubt"],
)
def test_a_certain_type_is_stored_and_municipalities_are_not_asked_about(
    tmp_path: Path, confidence: str, write: bool, types: dict[str, str]
) -> None:
    cadre, out = Cadre(), StringIO()
    with (
        Cache(f"sqlite:///{tmp_path / 'cache.db'}") as cache,
        Inference(cache, concurrency=1, model=answer(confidence)) as llm,
        Client(transport=MockTransport(unused)) as http,
        CadreClient(transport=MockTransport(cadre)) as client,
    ):
        cache.put_items(
            {
                "Q100": entity("Q100", "Firm"),
                "Q101": entity("Q101", "Town", P31=[link("Q86442081")]),
                "Q86442081": entity("Q86442081", "administration municipale"),
            }
        )
        api = Session(client, WikidataClient(cache, http), SparqlClient(cache, http), 1)
        run_align(api, Aligner(client, llm, "test"), {1}, None, write, out, TODAY)
    assert cadre.types == types
    assert [r["label"] for r in csv.DictReader(StringIO(out.getvalue()))] == ["Q100"]


def test_the_model_reads_current_owners_with_their_shares() -> None:
    share = claim({"amount": "+0.14", "unit": "1"})
    firm = entity(
        "Q100",
        "Firm",
        P31=[link("Q1")],
        P127=[link("Q183", P1107=share), link("Q2", P582=when("1990-01-01"))],
    )
    with Cache("sqlite://") as cache, Client(transport=MockTransport(unused)) as http:
        cache.put_items({"Q1": entity("Q1", "bank"), "Q183": entity("Q183", "Germany")})
        with CadreClient(transport=MockTransport(unused)) as client:
            wd = WikidataClient(cache, http)
            api = Session(client, wd, SparqlClient(cache, http), 1)
            lines = evidence(api, {"Q100": Item("Q100", firm)}, TODAY)
    assert lines == {"Q100": ["classes: bank", "owned by: Germany (14%)"]}


def test_every_case_of_the_evaluation_is_listed_once() -> None:
    cases = read_gold()
    assert len({c["qid"] for c in cases}) == len(cases)
