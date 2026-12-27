"""Titles from articles become offices, matched to cadre's positions or new ones."""

import csv
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from cadet import CadreClient
from httpx2 import MockTransport, Request, Response
from pepkit import Cache
from pepkit.llm import Inference
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from jobs.wikipedia_extract.__main__ import TENURES
from jobs.wikipedia_extract.bodies import Institution, Mention, Merged
from jobs.wikipedia_extract.catalogue import Subject, Typed, assign, typing
from jobs.wikipedia_extract.country import Country
from jobs.wikipedia_extract.extract import Body, Held, Tenure, read_tenures
from jobs.wikipedia_extract.offices import (
    Placed,
    Positions,
    Title,
    place,
    sorting,
    titles,
)
from jobs.wikipedia_extract.place import write_placed
from jobs.wikipedia_extract.places import Places

Row = dict[str, Any]
NOW = "2026-03-01T00:00:00Z"
TIMES = {"created_at": NOW, "updated_at": NOW, "changed_at": NOW}
RECORD = {"namespace": "src", "key": "1", "created_at": NOW, "updated_at": NOW}
COUNTRY = Country.model_validate(
    {"code": "mt", "languages": ["en"], "sweep": [{"category": "Ministers"}]}
)
PLACES = {1: ("Malta", "mt"), 2: ("Gozo", None), 6: ("Global", "zz")}


def territory(pk: int) -> Row:
    label, code = PLACES[pk]
    return {
        **TIMES,
        "id": pk,
        "code": code,
        "label": label,
        "level": "regional" if code is None else "national",
        "is_country": code is not None,
        "parent_id": 1 if code is None else None,
        "status": "active",
        "population": None,
        "records": [RECORD],
        "facts": {},
    }


def position(pk: int, label: str, code: str | None = None) -> Row:
    return {
        **TIMES,
        "id": pk,
        "label": label,
        "position_type_code": code,
        "territory_id": 1,
        "receiving_territory_id": None,
        "body_id": None,
        "status": "active",
        "dissolution_date": None,
        "expected_size": None,
        "records": [RECORD],
        "facts": {},
    }


POSITIONS = [
    position(1, "Bishop of Gozo", "religious.head"),
    position(2, "Finance Minister", "government.minister"),
]


def serve(request: Request) -> Response:
    path = request.url.path.removeprefix("/api/1/")
    if path.startswith("territories/"):
        ref = path.split("/")[-1]
        codes = {code: pk for pk, (_, code) in PLACES.items() if code}
        return Response(200, json=territory(codes.get(ref) or int(ref)))
    if path.startswith("positions/"):
        return Response(200, json=POSITIONS[int(path.split("/")[-1]) - 1])
    here = request.url.params.get("territory") == "1"
    rows = [{k: v for k, v in p.items() if k != "facts"} for p in POSITIONS if here]
    page = {"total": len(rows), "limit": 1000, "offset": 0}
    return Response(200, json={"results": rows, **page})


@pytest.fixture
def cadre() -> Iterator[CadreClient]:
    with CadreClient("http://cadre", "t", transport=MockTransport(serve)) as client:
        yield client


class Models:
    """Answers in turn, the last answer repeatedly, and keeps what it was asked."""

    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        self.asked: list[str] = []

    def __call__(self, *answers: Row) -> Inference:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            answer = answers[min(len(self.asked), len(answers) - 1)]
            self.asked.append(str(messages[0].parts))
            tool = info.output_tools[0].name
            return ModelResponse(parts=[ToolCallPart(tool, answer)])

        cache = Cache(f"sqlite:///{self.tmp_path / 'cache.db'}")
        return Inference(cache, concurrency=1, model=FunctionModel(respond))


@pytest.fixture
def models(tmp_path: Path) -> Models:
    return Models(tmp_path)


def held(title: str, body: Body | None = None, place: str | None = "Malta") -> Held:
    tenure = Tenure(
        title=title,
        territory=place,
        body=body,
        constituency=None,
        start="1998",
        end=None,
        status="unknown",
        acting=False,
        quotes=["One", "Two"],
    )
    return Held("Q1", tenure, "http://wiki")


def institution(cadre: CadreClient, home: str = "mt", permanent: bool = True) -> Merged:
    found = Institution(
        name="Fund",
        type="agency",
        permanent=permanent,
        international=home == "zz",
        reason="",
        mentions=[1],
    )
    place = cadre.get_territory(home)
    return Merged(found, [Mention("Fund", place)], place, "new")


def title(
    cadre: CadreClient,
    name: str,
    code: str | None = "government.minister",
    sure: str = "high",
    where: str | int | None = "mt",
    within: Merged | None = None,
) -> Title:
    typed = {"number": 1, "code": code, "confidence": sure, "reason": ""}
    return Title(
        name,
        cadre.get_territory(where) if where else None,
        within,
        within.institution.name if within else "",
        [held(name)],
        Typed.model_validate(typed) if code else None,
    )


def office(name: str, *mentions: int, **values: Any) -> Row:
    defaults: Row = {
        "position": None,
        "doubles": [],
        "confidence": "high",
        "reason": "r",
    }
    return {"name": name, "mentions": list(mentions), **defaults, **values}


def run(
    cadre: CadreClient, models: Models, found: list[Title], *answers: list[Row]
) -> list[Placed]:
    with models(*({"offices": a} for a in answers)) as llm:
        return place(llm, sorting("test"), COUNTRY, Positions(cadre), found)


@pytest.mark.parametrize(
    "wrong",
    [
        [{"number": 1, "code": "soe.head"}],
        [{"number": 1, "code": "soe.head"}, {"number": 2, "code": "soe.boss"}],
    ],
    ids=["left-out", "not-in-the-catalogue"],
)
def test_every_office_gets_a_type_of_the_catalogue(
    models: Models, wrong: list[Row]
) -> None:
    def types(rows: list[Row]) -> Row:
        return {"offices": [{"confidence": "high", "reason": "", **r} for r in rows]}

    right = [{"number": 1, "code": "soe.head"}, {"number": 2, "code": "soe.chair"}]
    subjects = [Subject("a", "Malta", "CEO"), Subject("b", "Malta", "Chairman")]
    with models(types(wrong), types(right)) as llm:
        found = assign(llm, typing("test", []), subjects, ["soe.head", "soe.chair"])
    assert {k: t.code for k, t in found.items()} == {"a": "soe.head", "b": "soe.chair"}


@pytest.mark.parametrize(
    "wrong",
    [
        [office("A", 1)],
        [office("A", 1, 2), office("B", 2)],
        [office("A", 1, 2, 3)],
        [office("A", 1, 2, position=99)],
        [office("A", 1, position=2), office("B", 2, position=2)],
    ],
    ids=["left-out", "used-twice", "not-listed", "unknown-position", "shared-position"],
)
def test_sorting_places_each_title_once_on_positions_that_exist(
    cadre: CadreClient, models: Models, wrong: list[Row]
) -> None:
    found = [title(cadre, "Finance Minister"), title(cadre, "Minister of Finance")]
    right = [office("Finance Minister", 1, 2, position=2)]
    (placed,) = run(cadre, models, found, wrong, right)
    assert (placed.size, len(models.asked)) == (2, 2)


@pytest.mark.parametrize(
    "where, answer, status, matched",
    [
        ("mt", {"position": 2, "confidence": "medium"}, "match", 2),
        ("mt", {"position": 2, "confidence": "low"}, "check", 2),
        ("mt", {}, "mint", None),
        (None, {}, "check", None),
    ],
    ids=["same", "guess", "none", "no-territory"],
)
def test_an_office_is_matched_or_minted_unless_that_is_unsure(
    cadre: CadreClient,
    models: Models,
    where: str | None,
    answer: Row,
    status: str,
    matched: int | None,
) -> None:
    found = [title(cadre, "Finance Minister", where=where)]
    (placed,) = run(cadre, models, found, [office("Finance Minister", 1, **answer)])
    assert (placed.status, placed.match and placed.match.id) == (status, matched)


@pytest.mark.parametrize(
    "bare, status",
    [("security_service.head", "check"), ("government.minister", "mint")],
    ids=["same-type", "other-type"],
)
def test_a_new_office_without_its_institution_may_be_a_double(
    cadre: CadreClient, models: Models, bare: str, status: str
) -> None:
    police = title(
        cadre, "Commissioner", "security_service.head", within=institution(cadre)
    )
    found = [police, title(cadre, "Police Commissioner", bare)]
    placed = run(cadre, models, found, [office("Head", 1)], [office("Chief", 1)])
    by_scope = {p.titles[0].within: p.status for p in placed}
    assert by_scope == {"Fund": "mint", "": status}


@pytest.mark.parametrize(
    "types, written",
    [
        ([("government.minister", "high")], "government.minister"),
        ([("other_position", "high")], "other_position"),
        ([("government.minister", "medium")], ""),
        ([("government.minister", "high"), ("soe.head", "high")], ""),
    ],
    ids=["sure", "not-exposed", "unsure", "disputed"],
)
def test_a_new_position_is_only_given_a_type_beyond_doubt(
    cadre: CadreClient,
    models: Models,
    tmp_path: Path,
    types: list[tuple[str, str]],
    written: str,
) -> None:
    found = [title(cadre, f"T{n}", c, s) for n, (c, s) in enumerate(types)]
    answer = [office("Office", *range(1, len(types) + 1))]
    write_placed(tmp_path / "placed.csv", run(cadre, models, found, answer))
    with (tmp_path / "placed.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert {r["position_type"] for r in rows} == {written}
    assert {r["position_status"] for r in rows} == {"mint"}


def test_candidates_are_ordered_by_type_and_never_left_out_for_it(
    cadre: CadreClient,
) -> None:
    group = [title(cadre, "Minister of Finance")]
    assert [p.id for p in Positions(cadre).candidates(group)] == [2, 1]


def test_an_institution_of_a_region_may_be_filed_under_the_country(
    cadre: CadreClient,
) -> None:
    group = [title(cadre, "Bishop", where=2, within=institution(cadre))]
    assert {p.id for p in Positions(cadre).candidates(group)} == {1, 2}


@pytest.mark.parametrize(
    "home, place, expected",
    [("zz", "Malta", "Global"), ("mt", None, "Malta"), ("mt", "Gozo", "Gozo")],
    ids=["international", "none-given", "given"],
)
def test_an_office_takes_the_territory_of_an_international_institution(
    cadre: CadreClient, home: str, place: str | None, expected: str
) -> None:
    places = Places(cadre, "mt")
    where = cadre.get_territory(home)
    places.settled = {
        ("Q1", "Malta"): cadre.get_territory("mt"),
        ("Q1", "Gozo"): cadre.get_territory(2),
        ("Q1", "home"): where,
    }
    member = held("Member", Body(name="Fund", type="agency", territory="home"), place)
    (found,) = titles([member], places, [institution(cadre, home)])
    assert found.territory and found.territory.label == expected


def test_tenures_are_read_back_as_they_were_extracted(tmp_path: Path) -> None:
    tenure = held("Chair", Body(name="Fund", type="agency", territory=None)).tenure
    row = {
        **tenure.model_dump(exclude={"quotes", "body"}),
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
    assert read_tenures(tmp_path / "tenures.csv") == [Held("Q1", tenure, "http://wiki")]
