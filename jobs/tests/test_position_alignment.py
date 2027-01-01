"""Reconcile ranks the types for a position; the model may only pick among them."""

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from cadet import CadreClient
from httpx2 import MockTransport, Request, Response
from pepkit import Cache
from pepkit.llm import Answer, Inference
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from jobs.position_alignment.__main__ import queue, run_align
from jobs.position_alignment.context import Lookup, PositionContext
from jobs.position_alignment.decide import (
    Case,
    alignment,
    candidates,
    decide,
    render,
)
from jobs.position_alignment.gold import Outcome, Verdict, append, measure, read
from jobs.position_alignment.seed import Seed, Seeded, run_seed

NOW = "2026-03-01T00:00:00Z"
TIMES = {"created_at": NOW, "updated_at": NOW, "changed_at": NOW}
Row = dict[str, Any]


def fact(prop: str, value: str, lang: str | None = None, rank: str = "web") -> Row:
    return {
        "id": 1,
        "namespace": "src",
        "key": "1",
        "value": value,
        "original_value": None,
        "lang": lang,
        "source_url": None,
        "origin": None,
        "rank": rank,
        "author": 1,
        "created_at": NOW,
        "updated_at": NOW,
    }


def territory(pk: int, label: str, parent: int | None) -> Row:
    return {
        **TIMES,
        "id": pk,
        "code": None,
        "label": label,
        "level": "municipal" if parent else "national",
        "is_country": parent is None,
        "parent_id": parent,
        "status": "active",
        "population": None,
        "records": [],
        "facts": {},
    }


def position_type(code: str) -> Row:
    return {
        **TIMES,
        "code": code,
        "body_type_code": code.split(".")[0] if "." in code else None,
        "role": "head",
        "label": code,
        "description": None,
        "topics": [],
        "examples": [],
        "score": 1.0,
    }


class Cadre:
    """A cadre holding one unaligned position in Munich, Germany."""

    def __init__(self, hits: list[str], current: str | None = None) -> None:
        self.hits = hits
        self.current = current
        self.writes: list[tuple[str, Row]] = []
        self.position: Row = {
            **TIMES,
            "id": 7,
            "position_type_code": None,
            "territory_id": 2,
            "receiving_territory_id": None,
            "body_id": None,
            "label": "Oberbürgermeister",
            "status": "active",
            "dissolution_date": None,
            "expected_size": None,
            "records": [
                {"namespace": "src", "key": "p7", "created_at": NOW, "updated_at": NOW}
            ],
            "facts": {
                "name": [fact("name", "Mayor of Munich", "en")],
                "alias": [fact("alias", "Lord Mayor", rank="deprecated")],
                "description": [
                    fact("description", "Stadtoberhaupt", "deu"),
                    fact("description", "head of the city", "eng"),
                    fact("description", "Head of the city", "eng"),
                ],
                "notes": [fact("notes", "elected mayor", "eng")],
            },
        }

    def __call__(self, request: Request) -> Response:
        path = request.url.path.removeprefix("/api/1/")
        if path == "positions":
            wanted = request.url.params.get_list("territory")
            page = [{k: v for k, v in self.position.items() if k != "facts"}]
            if wanted and str(self.position["territory_id"]) not in wanted:
                page = []
            return Response(
                200, json={"results": page, "total": 1, "limit": 1000, "offset": 0}
            )
        paths = ("positions/7", "positions/r/src/p7", "positions/r/wikidata/Q7")
        if path in paths and request.method == "GET":
            return Response(
                200, json={**self.position, "position_type_code": self.current}
            )
        if path in paths:
            self.writes.append((path, json.loads(request.content)))
            return Response(200, json=self.position)
        if path.startswith("territories/"):
            pk = int(path.split("/")[1])
            return Response(
                200, json=territory(pk, *{1: ("Germany", None), 2: ("Munich", 1)}[pk])
            )
        if path == "bodies/r/wikidata/Q7":
            body: Row = {
                **TIMES,
                "id": 7,
                "body_type_code": self.current,
                "territory_id": 2,
                "receiving_territory_id": None,
                "parent_id": None,
                "label": "Stadtrat",
                "status": "active",
                "dissolution_date": None,
                "expected_size": None,
                "records": [],
                "facts": {},
            }
            if request.method != "GET":
                self.writes.append((path, json.loads(request.content)))
            return Response(200, json=body)
        if path == "body-types":
            rows: list[Row] = [
                {
                    **TIMES,
                    "code": code,
                    "label": code,
                    "description": None,
                    "topics": [],
                    "examples": [],
                }
                for code in ("government", "legislature")
            ]
            return Response(
                200,
                json={"results": rows, "total": len(rows), "limit": 1000, "offset": 0},
            )
        if path == "position-types/_reconcile":
            results = [position_type(code) for code in self.hits]
            return Response(
                200,
                json={
                    "results": results,
                    "total": len(results),
                    "limit": 10,
                    "offset": 0,
                },
            )
        if path == "position-types":
            codes = [
                "government.head",
                "legislature.head",
                "not_a_position",
                "honour",
                "unclassified",
                "other_position",
            ]
            rows = [position_type(code) for code in codes]
            for row in rows:
                del row["score"]
            return Response(
                200,
                json={"results": rows, "total": len(rows), "limit": 1000, "offset": 0},
            )
        return Response(404, json={"detail": path})


def model(*answers: Row) -> FunctionModel:
    """Answer each model request with the next decision, as the output tool call."""
    queue = list(answers)

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        args = queue.pop(0)
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, args)])

    return FunctionModel(respond)


@pytest.fixture
def cache(tmp_path: Path) -> Iterator[Cache]:
    with Cache(f"sqlite:///{tmp_path / 'cache.db'}") as cache:
        yield cache


def context(cadre: Cadre) -> PositionContext:
    with CadreClient(transport=MockTransport(cadre)) as client:
        lookup = Lookup(client)
        return lookup.context(next(client.all_positions(aligned=False)))


def test_context_carries_live_names_english_notes_and_territory_chain() -> None:
    ctx = context(Cadre([]))
    assert ctx.ref == "src:p7"
    assert [n.value for n in ctx.names] == ["Mayor of Munich"]
    assert ctx.notes == ["head of the city", "elected mayor"]
    assert ctx.territory == ["Munich", "Germany"]
    assert ctx.queries() == ["Oberbürgermeister", "Mayor of Munich"]


@pytest.mark.parametrize(
    "body_type, own",
    [(None, []), ("legislature", ["legislature.head"]), ("government", [])],
    ids=["no-body-type", "not-found", "already-found"],
)
def test_candidates_always_offer_the_types_of_the_body_and_the_stubs(
    body_type: str | None, own: list[str]
) -> None:
    cadre = Cadre(["not_a_position", "government.head"])
    with CadreClient(transport=MockTransport(cadre)) as client:
        lookup = Lookup(client)
        ctx = lookup.context(next(client.all_positions(aligned=False)))
        ctx = ctx.model_copy(update={"body_type": body_type})
        hits = candidates(client, ctx, 10, lookup.position_types)
        prompt = render(ctx, hits, lookup.body_types, lookup.position_types)
    assert [h.code for h in hits] == [
        "not_a_position",
        "government.head",
        *own,
        "honour",
        "unclassified",
        "other_position",
    ]
    assert "legislature.head" in prompt


def test_pick_is_one_of_the_candidates(cache: Cache) -> None:
    answers = model(
        {"code": "legislature.head", "confidence": "high", "reason": "x"},
        {"code": "government.head", "confidence": "high", "reason": "y"},
    )
    cadre = Cadre(["government.head"])
    with (
        CadreClient(transport=MockTransport(cadre)) as client,
        Inference(cache, model=answers) as llm,
    ):
        lookup = Lookup(client)
        ctx = lookup.context(next(client.all_positions(aligned=False)))
        case = Case(ctx, candidates(client, ctx, 10, lookup.position_types))
        (answer,) = decide(llm, alignment(), lookup, [case])
    assert isinstance(answer, Answer)
    assert (answer.id, answer.output.code) == ("src:p7", "government.head")


@pytest.mark.parametrize(
    "territories, found",
    [(None, 1), ({1}, 0), ({1, 2}, 1), (set(range(1, 500)), 1)],
    ids=["everywhere", "elsewhere", "among-several", "among-very-many"],
)
def test_queue_holds_the_unaligned_positions_of_the_territories(
    territories: set[int] | None, found: int
) -> None:
    with CadreClient(transport=MockTransport(Cadre([]))) as client:
        assert len(list(queue(client, territories, set()))) == found


@pytest.mark.parametrize(
    "confidence, current, written",
    [
        ("high", None, "yes"),
        ("medium", None, "no"),
        ("high", "government.deputy_head", "aligned meanwhile"),
    ],
    ids=["high-pick-written", "medium-pick-kept", "aligned-meanwhile-kept"],
)
def test_align_writes_high_confidence_picks_to_unaligned_positions(
    cache: Cache, confidence: str, current: str | None, written: str
) -> None:
    cadre = Cadre(["government.head"], current)
    answers = model(
        {"code": "government.head", "confidence": confidence, "reason": "mayor"}
    )
    task = alignment()
    out = StringIO()
    with (
        CadreClient(transport=MockTransport(cadre)) as client,
        Inference(cache, model=answers) as llm,
    ):
        run_align(client, llm, task, 10, None, None, True, out)
    assert f",{written}," in out.getvalue()
    expected = [
        (
            "positions/r/src/p7",
            {
                "position_type_code": "government.head",
                "audit": {"note": f"{task.note}: mayor"},
            },
        )
    ]
    assert cadre.writes == (expected if written == "yes" else [])


@pytest.mark.parametrize(
    "outcomes, recall_1, recall_5, accuracy, abstention",
    [
        ([("a", ["a", "b"], "a")], 1.0, 1.0, 1.0, 0.0),
        ([("a", ["b", "c", "a"], "b")], 0.0, 1.0, 0.0, 0.0),
        ([("a", ["b"], None)], 0.0, 0.0, 0.0, 0.0),
        ([(None, ["b"], None), (None, ["b"], "b")], 0.0, 0.0, 0.0, 0.5),
    ],
    ids=["found-and-picked", "found-but-mispicked", "not-found", "no-fit-abstains"],
)
def test_measure_separates_reconcile_recall_from_pick_accuracy(
    outcomes: list[tuple[str | None, list[str], str | None]],
    recall_1: float,
    recall_5: float,
    accuracy: float,
    abstention: float,
) -> None:
    metrics = measure(
        [
            Outcome(f"r{i}", "x", gold, cands, pick)
            for i, (gold, cands, pick) in enumerate(outcomes)
        ],
        (1, 5),
    )
    assert (metrics.recall(1), metrics.recall(5)) == (recall_1, recall_5)
    assert (metrics.accuracy, metrics.abstention) == (accuracy, abstention)


def test_latest_verdict_for_a_position_wins(tmp_path: Path) -> None:
    ctx = context(Cadre([]))
    path = tmp_path / "gold.jsonl"
    for code in ("government.head", None):
        append(path, Verdict(context=ctx, code=code, labelled_at=datetime.now(UTC)))
    assert [(v.context, v.code) for v in read(path)] == [(ctx, None)]


@pytest.mark.parametrize(
    "qid, current, outcome",
    [
        ("Q7", None, "aligned"),
        ("Q7", "own", "unchanged"),
        ("Q7", "other", "conflict"),
        ("Q8", None, "missing"),
    ],
)
@pytest.mark.parametrize(
    "resource, own, other",
    [
        ("position", "government.head", "legislature.head"),
        ("body", "government", "legislature"),
    ],
)
def test_seed_only_types_what_cadre_holds_without_a_type(
    resource: Seeded,
    own: str,
    other: str,
    qid: str,
    current: str | None,
    outcome: str,
) -> None:
    codes = {None: None, "own": own, "other": other}
    cadre = Cadre([], codes[current])
    seed = Seed(qid=qid, type=own, label="x")
    with CadreClient(transport=MockTransport(cadre)) as client:
        assert run_seed(client, resource, [seed], write=True) == {outcome: 1}
    assert [data[f"{resource}_type_code"] for _, data in cadre.writes] == (
        [own] if outcome == "aligned" else []
    )


def test_seed_with_an_unknown_type_writes_nothing() -> None:
    cadre = Cadre([])
    seeds = [
        Seed(qid="Q7", type=code, label="x") for code in ("government.head", "nope")
    ]
    with (
        CadreClient(transport=MockTransport(cadre)) as client,
        pytest.raises(ValueError, match="nope"),
    ):
        run_seed(client, "position", seeds, write=True)
    assert cadre.writes == []
