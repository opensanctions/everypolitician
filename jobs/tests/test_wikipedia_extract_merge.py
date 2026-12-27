"""Names from articles become territories and institutions that cadre knows."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Literal

import pytest
from cadet import CadreClient
from httpx2 import MockTransport, Request, Response
from pepkit import Cache
from pepkit.llm import Inference
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from jobs.wikipedia_extract.bodies import (
    Institution,
    Known,
    Mention,
    Merged,
    collect,
    match,
    matching,
    merge,
    merging,
)
from jobs.wikipedia_extract.country import Country
from jobs.wikipedia_extract.extract import Body, Held, Tenure
from jobs.wikipedia_extract.places import Places, placement

Row = dict[str, Any]
NOW = "2026-03-01T00:00:00Z"
TIMES = {"created_at": NOW, "updated_at": NOW, "changed_at": NOW}
RECORD = {"namespace": "src", "key": "1", "created_at": NOW, "updated_at": NOW}
COUNTRY = Country.model_validate(
    {"code": "mt", "languages": ["en"], "sweep": [{"category": "Ministers"}]}
)
# Ids by label. Malta holds two places called Żebbuġ, and a town called Rabat.
PLACES = {1: "Malta", 2: "Żebbuġ", 3: "Żebbuġ", 4: "Rabat", 5: "Morocco", 6: "Global"}
CODES = {"mt": 1, "ma": 5, "zz": 6}


def territory(pk: int) -> Row:
    top = pk in CODES.values()
    return {
        **TIMES,
        "id": pk,
        "code": None,
        "label": PLACES[pk],
        "level": "national" if top else "municipal",
        "is_country": top,
        "parent_id": None if top else 1,
        "status": "active",
        "population": None,
        "records": [RECORD],
        "facts": {},
    }


def body(pk: int, label: str) -> Row:
    return {
        **TIMES,
        "id": pk,
        "label": label,
        "body_type_code": None,
        "territory_id": 1,
        "receiving_territory_id": None,
        "parent_id": None,
        "status": "active",
        "dissolution_date": None,
        "expected_size": None,
        "records": [RECORD],
        "facts": {},
    }


BODIES = [body(1, "Parliament"), body(2, "Central Bank of Malta")]


def serve(request: Request) -> Response:
    path = request.url.path.removeprefix("/api/1/")
    results: list[Row] = []
    if path == "territories/_reconcile":
        query = json.loads(request.content)
        home = {1, 2, 3, 4} if query.get("territory") else set(PLACES)
        found = [pk for pk in sorted(home) if PLACES[pk] == query["names"][0]]
        results = [{**territory(pk), "score": 1.0} for pk in found]
        for row in results:
            del row["facts"]
    elif path.startswith("territories/"):
        ref = path.split("/")[-1]
        return Response(200, json=territory(CODES.get(ref) or int(ref)))
    elif path == "bodies":
        results = [{k: v for k, v in b.items() if k != "facts"} for b in BODIES]
    elif path.startswith("bodies/") and request.method == "GET":
        return Response(200, json=BODIES[int(path.split("/")[-1]) - 1])
    page = {"total": len(results), "limit": 1000, "offset": 0}
    return Response(200, json={"results": results, **page})


@pytest.fixture
def cadre() -> Iterator[CadreClient]:
    with CadreClient("http://cadre", "t", transport=MockTransport(serve)) as client:
        yield client


class Models:
    """Answers in turn, and remembers how often it was asked."""

    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        self.asked = 0

    def __call__(self, *answers: Row) -> Inference:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            answer = answers[min(self.asked, len(answers) - 1)]
            self.asked += 1
            tool = info.output_tools[0].name
            return ModelResponse(parts=[ToolCallPart(tool, answer)])

        cache = Cache(f"sqlite:///{self.tmp_path / 'cache.db'}")
        return Inference(cache, concurrency=1, model=FunctionModel(respond))


@pytest.fixture
def models(tmp_path: Path) -> Models:
    return Models(tmp_path)


def choice(code: str | None, confidence: str = "high") -> Row:
    return {"code": code, "confidence": confidence, "reason": "r"}


def institution(name: str, *mentions: int, **values: Any) -> Row:
    defaults = {"type": "agency", "permanent": True, "international": False}
    return {
        "name": name,
        "reason": "r",
        "mentions": list(mentions),
        **defaults,
        **values,
    }


def held(place: str | None, name: str | None = None, key: str = "Q1") -> Held:
    found = Body(name=name, type="agency", territory=place) if name else None
    return Held(
        key,
        Tenure(
            title="Chair",
            territory=place,
            body=found,
            constituency=None,
            start=None,
            end=None,
            status="unknown",
            acting=False,
            quotes=["Chair"],
        ),
    )


@pytest.mark.parametrize(
    "name, answer, expected, asked",
    [
        ("Malta", None, 1, 0),
        ("Żebbuġ", choice("3"), 3, 1),
        ("Żebbuġ", choice("3", "low"), None, 1),
        ("Rabat", choice("4"), 4, 1),
        ("Atlantis", None, None, 0),
    ],
    ids=["country", "two-bearers", "guess", "town-named-like-a-capital", "unknown"],
)
def test_a_place_is_looked_up_and_chosen_only_where_it_is_unclear(
    cadre: CadreClient,
    models: Models,
    name: str,
    answer: Row | None,
    expected: int | None,
    asked: int,
) -> None:
    places = Places(cadre, "mt")
    with models(answer or choice(None)) as llm:
        places.settle(llm, placement("test"), [held(name)])
    found = places.of("Q1", name)
    assert (found.id if found else None, models.asked) == (expected, asked)


def merged(cadre: CadreClient, llm: Inference, *tenures: Held) -> list[Merged]:
    places = Places(cadre, "mt")
    places.settle(llm, placement("test"), tenures)
    mentions = collect(tenures, places)
    return merge(llm, merging("test", []), COUNTRY, mentions, places.everywhere)


@pytest.mark.parametrize(
    "wrong",
    [
        [institution("Bank", 1)],
        [institution("Bank", 1, 2), institution("Banka", 2)],
        [institution("Bank", 1, 2, 3)],
        [institution("Invented", 1, 2)],
    ],
    ids=["left-out", "used-twice", "not-listed", "name-not-listed"],
)
def test_merging_places_each_name_once_and_invents_none(
    cadre: CadreClient, models: Models, wrong: list[Row]
) -> None:
    right = {"institutions": [institution("Bank", 1, 2)]}
    tenures = [held("Malta", "Bank"), held("Malta", "Banka", "Q2")]
    with models({"institutions": wrong}, right) as llm:
        (bank,) = merged(cadre, llm, *tenures)
    assert [m.name for m in bank.mentions] == ["Bank", "Banka"]
    assert models.asked == 2


@pytest.mark.parametrize(
    "international, label", [(True, "Global"), (False, None)], ids=["yes", "no"]
)
def test_an_international_body_without_a_territory_is_global(
    cadre: CadreClient, models: Models, international: bool, label: str | None
) -> None:
    answer = institution("Fund", 1, international=international)
    with models({"institutions": [answer]}) as llm:
        (fund,) = merged(cadre, llm, held(None, "Fund"))
    assert (fund.territory.label if fund.territory else None) == label


@pytest.mark.parametrize(
    "found, answers, expected",
    [
        ([{}], [choice("2")], [("match", 2)]),
        ([{}], [choice(None)], [("new", None)]),
        ([{}], [choice("2", "low")], [("check", 2)]),
        ([{}, {}], [choice("2")], [("check", 2), ("check", 2)]),
        ([{"permanent": False}], [choice("2")], [("not permanent", None)]),
        ([{"home": False}], [choice(None)], [("check", None)]),
    ],
    ids=["same", "none", "guess", "two-for-one-body", "one-off", "no-territory"],
)
def test_only_a_clear_match_or_a_new_body_needs_no_person_to_decide(
    cadre: CadreClient,
    models: Models,
    found: list[Row],
    answers: list[Row],
    expected: list[tuple[str, int | None]],
) -> None:
    malta = cadre.get_territory("mt")
    institutions = []
    for n, values in enumerate(found):
        home = malta if values.get("home", True) else None
        name = f"Bank {n}"
        judged = Institution.model_validate(
            institution(name, 1, permanent=values.get("permanent", True))
        )
        status: Literal["new", "not permanent"]
        status = "new" if judged.permanent else "not permanent"
        institutions.append(Merged(judged, [Mention(name, home)], home, status))
    with models(*answers) as llm:
        match(llm, matching("test"), Known(cadre), institutions)
    assert [(m.status, m.match and m.match.id) for m in institutions] == expected
