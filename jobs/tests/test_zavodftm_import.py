"""The office-holders a zavod crawler publishes enter cadre with their terms."""

import csv
import json
from collections.abc import Callable
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path

import duckdb
import pytest
from cadet import CadreClient
from httpx2 import MockTransport, Request, Response

from jobs.zavodftm_import import build_facts, run
from jobs.zavodftm_import.source import (
    Dataset,
    Entity,
    Statement,
    read_qids,
    read_statements,
)
from tests.factories import BASE, NOW, TIMES, Row

TODAY = datetime(2026, 12, 31, tzinfo=UTC)
URL = "https://parliament.example/members"
PAGE = "https://parliament.example/members/1"
Import = Callable[..., tuple[list[Row], dict[str, Row]]]


def entity(id: str, schema: str, **props: str | list[str]) -> Entity:
    values = {k: [v] if isinstance(v, str) else v for k, v in props.items()}
    return Entity(id, schema, {k: [Statement(v) for v in s] for k, s in values.items()})


def person(**props: str | list[str]) -> Entity:
    return entity("xx-1", "Person", **{"name": "Alex Smith", **props})


def term(**props: str | list[str]) -> Entity:
    return entity("xx-t1", "Occupancy", **{"holder": "xx-1", "post": "Q10", **props})


def position(id: str = "Q10", **props: str | list[str]) -> Entity:
    return entity(id, "Position", **{"name": "Member", "country": "mt", **props})


def dataset(*entities: Entity, **qids: str) -> Dataset:
    merged = {k.replace("_", "-"): v.split() for k, v in qids.items()}
    found = {"Q10": ["Q10"], **merged}
    return Dataset("xx_parl", URL, True, {e.id: e for e in entities}, found)


def record(namespace: str, key: str) -> Row:
    return {**TIMES, "namespace": namespace, "key": key}


def held_person(id: int, born: str | None = None, *records: Row) -> Row:
    return {
        "id": id,
        "label": "Someone",
        "birth_date": born,
        "death_date": None,
        "status": "active",
        "out_of_scope_since": None,
        **TIMES,
        "changed_at": NOW,
        "records": list(records),
        "country_ids": [],
        "facts": {},
    }


OFFICE: Row = {
    **BASE,
    "id": 10,
    "label": "Member of Parliament",
    "position_type_code": "legislature.member",
    "territory_id": 1,
    "receiving_territory_id": None,
    "body_id": None,
    "facts": {},
}
TERRITORY: Row = {
    "id": 1,
    "label": "Malta",
    "level": "national",
    "code": "mt",
    "is_country": True,
    "parent_id": None,
    "population": None,
    "status": "active",
    "records": [],
    **TIMES,
    "changed_at": NOW,
    "facts": {},
}
KNOWN: Row = {"positions/r/wikidata/Q10": OFFICE, "territories/r/rigour/mt": TERRITORY}


@pytest.fixture
def load() -> Import:
    """Import a dataset into a cadre with the given holdings; returns rows and writes."""

    def call(
        data: Dataset, write: bool = True, **held: Row
    ) -> tuple[list[Row], dict[str, Row]]:
        writes: dict[str, Row] = {}
        stored = KNOWN | held

        def serve(request: Request) -> Response:
            path = request.url.path.removeprefix("/api/1/")
            if request.method == "PATCH":
                writes[path] = json.loads(request.content)
                return Response(201, json={"id": 100 + len(writes), "facts": {}})
            if path in stored:
                return Response(200, json=stored[path])
            return Response(404, json={"detail": "Unknown"})

        out = StringIO()
        with CadreClient(transport=MockTransport(serve)) as client:
            run(client, 5, data, TODAY, write, out)
        return list(csv.DictReader(StringIO(out.getvalue()))), writes

    return call


def test_published_files_keep_the_source_ids_and_statement_details(
    tmp_path: Path,
) -> None:
    path = tmp_path / "statements.parquet"
    with duckdb.connect() as db:
        rows = db.sql(
            """SELECT * FROM (VALUES
                ('xx-1', 'Person', 'name', 'Alex', 'eng', 'ALEX', false),
                ('xx-1', 'Person', 'name', 'Candidate', 'eng', NULL, true)
            ) t(entity_id, "schema", prop, value, lang, original_value, external)"""
        )
        rows.write_parquet(str(path))
    read = read_statements(path)
    assert read["xx-1"].props == {"name": [Statement("Alex", "eng", "ALEX")]}
    lines = [
        json.dumps({"id": "Q2", "referents": ["xx-1", "Q1"]}),
        json.dumps({"id": "NK-1", "referents": ["xx-2"]}),
    ]
    assert read_qids(lines) == {key: ["Q1", "Q2"] for key in ("Q1", "Q2", "xx-1")}


@pytest.mark.parametrize(
    ("own", "holder", "cited"),
    [(PAGE, URL, PAGE), (None, PAGE, PAGE), (None, None, URL)],
    ids=["own page", "holder's page", "dataset"],
)
def test_facts_cite_the_nearest_page(
    own: str | None, holder: str | None, cited: str
) -> None:
    source = term(startDate="2020", **({"sourceUrl": own} if own else {}))
    who = person(**({"sourceUrl": holder} if holder else {}))
    (fact,) = build_facts(dataset(), source, who)["startDate"]
    assert (fact["source_url"], fact["rank"]) == (cited, "authority")


def test_facts_leave_out_what_cadre_refuses_or_derives() -> None:
    who = person(topics="role.pep", ethnicity="A", religion="B", sourceUrl=PAGE)
    assert build_facts(dataset(), who).keys() == {"name"}
    assert build_facts(dataset(), position()).keys() == {"name"}


def test_holders_are_written_with_their_terms(load: Import) -> None:
    data = dataset(person(), term(startDate="2020-01-01"), position(), xx_1="Q1")
    rows, writes = load(data)
    assert [r["decision"] for r in rows] == ["create"]
    assert writes.keys() == {"persons/r/zavod/xx-1", "tenures/r/zavod/xx-t1"}
    sent = writes["persons/r/zavod/xx-1"]
    assert sent["same_as"] == [{"namespace": "wikidata", "key": "Q1"}]
    assert sent["facts"]["wikidataId"][0]["value"] == "Q1"
    tenure = writes["tenures/r/zavod/xx-t1"]
    assert tenure["person"] == {"namespace": "zavod", "key": "xx-1"}
    assert tenure["position"] == {"namespace": "wikidata", "key": "Q10"}


OWN = "persons/r/zavod/xx-1"
OTHER = "persons/r/wikidata/Q1"
ITS_QID = held_person(1, None, record("wikidata", "Q1"))


@pytest.mark.parametrize(
    ("qids", "held", "attached"),
    [
        ("Q1", {OTHER: held_person(2, "1950-01-01")}, True),
        ("Q1", {OWN: held_person(1), OTHER: held_person(2)}, False),
        ("Q1", {OWN: held_person(1, None, record("wikidata", "Q9"))}, False),
        ("Q1 Q2", {OTHER: held_person(2)}, False),
        ("Q1 Q2", {OWN: ITS_QID, OTHER: ITS_QID}, True),
    ],
    ids=[
        "held by one person",
        "would merge",
        "has another QID",
        "one of several",
        "one of several, and known",
    ],
)
def test_a_qid_is_trusted_unless_people_may_be_mixed_up(
    load: Import, qids: str, held: dict[str, Row], attached: bool
) -> None:
    data = dataset(person(birthDate="1970-05-01"), term(), position(), xx_1=qids)
    rows, writes = load(data, **held)
    sent = writes[OWN]
    assert ("same_as" in sent, "wikidataId" in sent["facts"]) == (attached, attached)
    assert bool(rows[0]["reason"]) != attached
    assert rows[0]["decision"] == "create"


@pytest.mark.parametrize(
    ("office", "reason"),
    [
        (position("xx-p"), ""),
        (position("xx-q"), "position has several QIDs"),
        (position("xx-p", subnationalArea="Gozo"), "position is subnational"),
        (position("xx-p", country=["mt", "it"]), "position has no single country"),
        (position("xx-p", country="zz"), "cadre has no territory"),
    ],
    ids=[
        "one country",
        "several QIDs",
        "subnational",
        "two countries",
        "unknown territory",
    ],
)
def test_an_unknown_position_needs_a_country_of_its_own(
    load: Import, office: Entity, reason: str
) -> None:
    data = dataset(person(), term(post=office.id), office, xx_q="Q3 Q4")
    rows, writes = load(data)
    assert rows[0]["reason"].startswith(reason)
    assert ("positions/r/zavod/xx-p" in writes) == (not reason)
    assert (OWN in writes) == (not reason)


@pytest.mark.parametrize(
    ("props", "status"),
    [
        ({"status": "current"}, None),
        ({"status": "ended"}, "ended"),
        ({"status": "ended", "endDate": "2020"}, None),
    ],
)
def test_only_an_undated_end_is_sent_as_a_status(
    load: Import, props: dict[str, str], status: str | None
) -> None:
    _, writes = load(dataset(person(), term(**props), position()))
    tenure = writes["tenures/r/zavod/xx-t1"]
    assert tenure.get("status") == status
    assert "status" not in tenure["facts"]


@pytest.mark.parametrize(
    ("props", "kept"),
    [
        ({"deathDate": "2020-01-01"}, False),
        ({"deathDate": "2024"}, True),
        ({"birthDate": "1900"}, False),
    ],
)
def test_people_cadre_would_delete_are_left_out(
    load: Import, props: dict[str, str], kept: bool
) -> None:
    _, writes = load(dataset(person(**props), term(), position()))
    assert bool(writes) == kept


def test_a_tenure_is_never_moved_to_another_person(load: Import) -> None:
    dates = ("start_date", "end_date", "term_start", "term_end")
    tenure: Row = {
        "id": 7,
        "person": {"namespace": "zavod", "key": "xx-9"},
        "person_id": 9,
        "position": {"namespace": "wikidata", "key": "Q10"},
        "position_id": 10,
        **dict.fromkeys((*dates, "declaration_date", "ended_on")),
        "status": "unknown",
        "records": [],
        "facts": {},
        **TIMES,
        "changed_at": NOW,
    }
    held = {OWN: held_person(1), "tenures/r/zavod/xx-t1": tenure}
    rows, writes = load(dataset(person(), term(), position()), **held)
    assert rows[0]["decision"] == "skip" and not writes


def test_dry_run_writes_nothing(load: Import) -> None:
    rows, writes = load(dataset(person(), term(), position()), write=False)
    assert rows[0]["decision"] == "create" and not writes
