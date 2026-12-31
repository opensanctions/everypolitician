"""Mayors and councillors enter cadre typed, one of each per municipality."""

import csv
import json
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from cadet import CadreClient, Position, Territory
from httpx2 import Client, MockTransport, Request, Response
from pepkit import Cache
from pepkit.wikidata import WikidataClient

from jobs.wd_municipal import Office, decide, run
from tests.factories import BASE, NOW, Row, entity, territory, when

MAYOR, COUNCILLOR = "Q382617", "Q15113603"


def place(qid: str, pk: int, level: str) -> Territory:
    return territory(qid, pk).model_copy(
        update={"level": type(territory(qid, pk).level)(level)}
    )


AREAS = {
    "Q1": place("Q1", 1, "municipal"),
    "Q2": place("Q2", 2, "municipal"),
    "Q3": place("Q3", 3, "regional"),
}


def position(pk: int, territory_id: int, kind: str, qid: str | None = None) -> Position:
    record: Row = {"namespace": "wikidata", "key": qid}
    return Position.model_validate(
        {
            **BASE,
            "id": pk,
            "territory_id": territory_id,
            "receiving_territory_id": None,
            "body_id": None,
            "position_type_code": kind,
            "records": [{**record, "created_at": NOW, "updated_at": NOW}]
            if qid
            else [],
        }
    )


@pytest.mark.parametrize(
    "found, held, decisions",
    [
        ({MAYOR: {"Q10": ["Q1"]}, COUNCILLOR: {"Q11": ["Q1"]}}, [], ["create"] * 2),
        ({MAYOR: {"Q10": ["Q1", "Q2"]}}, [], ["skip: several places"]),
        ({MAYOR: {"Q10": ["Q9"]}}, [], ["skip: place not in cadre"]),
        ({MAYOR: {"Q10": ["Q3"]}}, [], ["skip: regional place"]),
        (
            {MAYOR: {"Q10": ["Q1"], "Q12": ["Q1"]}},
            [],
            ["skip: several offices for the place"] * 2,
        ),
        (
            {MAYOR: {"Q10": ["Q1"]}},
            [position(5, 2, "government.head", "Q10")],
            ["skip: in cadre"],
        ),
        (
            {MAYOR: {"Q10": ["Q1"]}, COUNCILLOR: {"Q11": ["Q1"]}},
            [position(5, 1, "government.head")],
            ["skip: cadre has one for the place", "create"],
        ),
    ],
    ids=[
        "one-of-each",
        "several-places",
        "unknown-place",
        "not-a-municipality",
        "two-for-a-place",
        "known-by-qid",
        "known-by-type-and-place",
    ],
)
def test_only_the_one_office_of_its_class_in_a_municipality_is_created(
    found: dict[str, dict[str, list[str]]], held: list[Position], decisions: list[str]
) -> None:
    assert [o.decision for o in decide(found, AREAS, held)] == decisions


@pytest.mark.parametrize("write", [True, False])
def test_an_office_is_created_with_its_type_and_place_on_write(
    tmp_path: Path, write: bool
) -> None:
    sent: list[Row] = []

    def cadre(request: Request) -> Response:
        sent.append({"path": request.url.path, **json.loads(request.content)})
        return Response(201, json={"id": 7})

    def wikidata(request: Request) -> Response:
        items: dict[str, Any] = {
            "Q10": entity("Q10", "Mayor of Old Town", P576=[when("2016-01-01")]),
            "Q11": {**entity("Q11", ""), "labels": {}},
        }
        return Response(200, json={"entities": items})

    given = [Office(q, "government.head", ["Q1"], AREAS["Q1"]) for q in ("Q10", "Q11")]
    out = StringIO()
    with (
        Cache(f"sqlite:///{tmp_path / 'cache.db'}") as cache,
        Client(transport=MockTransport(wikidata)) as http,
        CadreClient("http://cadre", "t", transport=MockTransport(cadre)) as client,
    ):
        run(client, WikidataClient(cache, http), given, write, out)
    rows = list(csv.DictReader(StringIO(out.getvalue())))
    assert [(r["decision"], r["cadre_id"]) for r in rows] == [
        ("create", "7" if write else ""),
        ("skip: no name", ""),
    ]
    assert len(sent) == write
    for call in sent:
        assert call["path"].endswith("/positions/r/wikidata/Q10")
        assert call["position_type_code"] == "government.head"
        assert call["territory"] == {"namespace": "wikidata", "key": "Q1"}
        assert call["status"] == "dissolved"
