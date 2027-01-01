"""The Wikidata holders of a country's PEP positions enter cadre with their terms."""

import csv
import json
from collections.abc import Callable
from datetime import date
from io import StringIO
from unittest.mock import Mock

import pytest
from cadet import CadreClient, Position
from httpx2 import MockTransport, Request, Response
from pepkit.wikidata import Item
from pepkit.wikidata.tenures import Appointment

from jobs.wd_holders import bygone, run
from tests.factories import Row, claim, entity, link, when

TODAY = date(2026, 12, 27)
HUMAN = [link("Q5")]
STAMP = "2026-01-01T00:00:00Z"
STAMPS = {"created_at": STAMP, "updated_at": STAMP, "changed_at": STAMP}


JULIAN = "http://www.wikidata.org/entity/Q1985786"
UNKNOWN: Row = {"mainsnak": {"snaktype": "somevalue"}, "rank": "normal"}


def old(time: str, precision: int) -> Row:
    """Date something in the Julian calendar, as Wikidata does before 1583."""
    return claim({"time": time, "precision": precision, "calendarmodel": JULIAN})


def held(key: str, qid: str, **qualifiers: Row) -> Row:
    return {**link(qid, "normal", **qualifiers), "id": key}


def record(key: str, namespace: str = "wikidata") -> Row:
    times = {"created_at": STAMP, "updated_at": STAMP}
    return {"namespace": namespace, "key": key, **times}


def position(id: int, code: str | None, territory: int = 1, qid: str = "") -> Row:
    return {
        "id": id,
        "position_type_code": code,
        "territory_id": territory,
        "receiving_territory_id": None,
        "body_id": None,
        "label": f"Office {id}",
        "status": "active",
        "dissolution_date": None,
        "expected_size": None,
        "records": [record(qid or f"Q{id}")],
        **STAMPS,
    }


ITEMS = {
    "Q10": entity(
        "Q10",
        "Minister",
        P1308=[held("Q10$both", "Q30"), held("Q10$only", "Q31")],
    ),
    "Q30": entity(
        "Q30",
        "Alex Smith",
        P31=HUMAN,
        P39=[
            held("Q30$first", "Q10", P580=when("2020-01-01")),
            held("Q30$elsewhere", "Q11"),
        ],
    ),
    "Q31": entity("Q31", "Sam Jones", P31=HUMAN),
    "Q32": entity(
        "Q32",
        "Robin Old",
        P31=HUMAN,
        P39=[held("Q32$term", "Q10")],
        P570=[when("1990-01-01")],
    ),
    "Q34": entity(
        "Q34",
        "Pat Undated",
        P31=HUMAN,
        P39=[held("Q34$term", "Q10", P580=when("1890-01-01"))],
    ),
    "Q33": entity("Q33", "Kim Moved", P31=HUMAN, P39=[held("Q33$moved", "Q10")]),
}


@pytest.fixture
def cadre() -> tuple[CadreClient, list[tuple[str, Row]]]:
    """A cadre that holds Q33's statement on another position, and records writes."""
    writes: list[tuple[str, Row]] = []

    def serve(request: Request) -> Response:
        path = request.url.path.removeprefix("/api/1/")
        if request.method == "PATCH":
            writes.append((path, json.loads(request.content)))
            return Response(201, json={"id": 100 + len(writes), "facts": {}})
        if path == "tenures/r/wikidata-p39/Q33-moved":
            columns = ("start_date", "end_date", "term_start", "term_end")
            tenure: Row = {
                "id": 7,
                "person": {"namespace": "wikidata", "key": "Q33"},
                "person_id": 3,
                "position": {"namespace": "wikidata", "key": "Q12"},
                "position_id": 12,
                **dict.fromkeys(columns),
                "declaration_date": None,
                "ended_on": None,
                "status": "unknown",
                "records": [],
                "facts": {},
                **STAMPS,
            }
            return Response(200, json=tenure)
        return Response(404, json={"detail": "Unknown"})

    return CadreClient(transport=MockTransport(serve)), writes


@pytest.fixture
def import_holders(
    cadre: tuple[CadreClient, list[tuple[str, Row]]],
) -> Callable[[bool], dict[str, Row]]:
    wd, service = Mock(), Mock()
    wd.fetch_items.side_effect = lambda keys: {
        q: Item(q, ITEMS[q]) for q in keys if q in ITEMS
    }
    people = ("Q30", "Q32", "Q33", "Q34")
    service.batches.return_value = [{"person": Mock(qid=q)} for q in people]
    office = Position.model_validate(position(10, "government.minister"))

    def call(write: bool) -> dict[str, Row]:
        out = StringIO()
        run(cadre[0], wd, service, 5, [office], TODAY, write, out)
        return {r["statement"]: r for r in csv.DictReader(StringIO(out.getvalue()))}

    return call


def test_holders_are_written_with_their_terms(
    cadre: tuple[CadreClient, list[tuple[str, Row]]],
    import_holders: Callable[[bool], dict[str, Row]],
) -> None:
    """The office only adds holders whose own item is silent about it.

    A statement cadre holds on another position is never moved, and someone left with
    no term is not created. Nor is someone long dead, by their own dates or their terms'.
    """
    rows = import_holders(True)
    assert {k: r["decision"] for k, r in rows.items()} == {
        "Q30-first": "create",
        "Q10-only": "create",
        "Q33-moved": "skip",
    }
    assert rows["Q33-moved"]["reason"] == "would reassign tenure 7"
    assert rows["Q10-only"]["reason"] == "undated"
    assert {path for path, _ in cadre[1]} == {
        "persons/r/wikidata/Q30",
        "persons/r/wikidata/Q31",
        "tenures/r/wikidata-p39/Q30-first",
        "tenures/r/wikidata-p1308/Q10-only",
    }
    tenure = dict(cadre[1])["tenures/r/wikidata-p39/Q30-first"]
    assert tenure["person"]["key"] == "Q30" and tenure["position"]["key"] == "Q10"


def test_dry_run_writes_nothing(
    cadre: tuple[CadreClient, list[tuple[str, Row]]],
    import_holders: Callable[[bool], dict[str, Row]],
) -> None:
    assert import_holders(False)["Q30-first"]["decision"] == "create"
    assert not cadre[1]


@pytest.mark.parametrize(
    ("terms", "life", "expected"),
    [
        ([{"P580": when("1923-12-31")}], {}, True),
        ([{"P580": when("1924-01-01", 9)}], {}, False),
        ([{"P580": old("+0913-00-00T00:00:00Z", 9)}], {}, True),
        ([{"P582": old("-1279-00-00T00:00:00Z", 9)}], {}, True),
        ([{"P580": when("1800-01-01", 8)}], {}, True),
        ([{"P580": when("1800-01-01", 7)}], {}, True),
        ([{"P580": when("1900-01-01", 7)}], {}, False),
        ([{"P580": when("1850-01-01")}, {"P585": when("1999-01-01")}], {}, False),
        ([{"P580": when("1850-01-01"), "P582": UNKNOWN}], {}, True),
        ([{"P580": when("1850-01-01")}], {"P569": [UNKNOWN]}, True),
        ([{"P580": when("1850-01-01")}], {"P569": [when("1950-01-01")]}, False),
        ([{"P582": UNKNOWN}], {}, False),
        ([{}], {}, False),
    ],
    ids=[
        "over-a-century-ago",
        "a-year-later",
        "julian",
        "before-the-common-era",
        "decade",
        "past-century",
        "century-that-may-reach-the-present",
        "latest-of-two-terms",
        "ended-unknown-when",
        "born-unknown-when",
        "birth-is-known",
        "only-an-unknown-date",
        "undated",
    ],
)
def test_terms_tell_who_is_long_gone_when_birth_and_death_are_unknown(
    terms: list[Row], life: dict[str, list[Row]], expected: bool
) -> None:
    claims = [held(f"Q1${i}", "Q10", **limits) for i, limits in enumerate(terms)]
    holder = Item("Q1", entity("Q1", "Someone", P39=claims, **life))
    found = [
        Appointment(holder, c, holder, c.statement_id or "", "P39", Mock())
        for c in holder.claims("P39")
    ]
    assert bygone(found, TODAY) is expected
