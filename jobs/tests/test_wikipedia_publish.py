"""What articles say about terms of office enters cadre beside what it holds."""

import datetime
from typing import Any

import pytest
from cadet import PositionDetail, Tenure

from jobs.wikipedia_extract.publish import Term, is_stale, person_facts, reconcile

STAMP = "2026-01-01T00:00:00Z"
STAMPS = {"created_at": STAMP, "updated_at": STAMP, "changed_at": STAMP}
MEMBER = "royal_household.member"
SENIOR = "royal_household.senior_member"


def term(
    start: str = "", end: str = "", status: str = "ended", kind: str | None = None
) -> Term:
    row = {"key": "Q1", "start": start, "end": end, "status": status}
    office = PositionDetail.model_construct(
        id=1, label="Minister", position_type_code=kind
    )
    return Term(row, office)


def stored(start: str | None, end: str | None, *keys: tuple[str, str]) -> Tenure:
    ref = {"namespace": "ep", "key": "1"}
    records = [
        {"namespace": n, "key": k, "created_at": STAMP, "updated_at": STAMP}
        for n, k in keys or [("wikidata-p39", "s")]
    ]
    values: dict[str, Any] = {
        "id": 7,
        "person": ref,
        "person_id": 1,
        "position": ref,
        "position_id": 1,
        "start_date": start,
        "end_date": end,
        "term_start": None,
        "term_end": None,
        "declaration_date": None,
        "ended_on": None,
        "status": "unknown",
        "records": records,
        **STAMPS,
    }
    return Tenure.model_validate(values)


OWN = ("wikipedia-tenure", "Q1-1-2013")


@pytest.mark.parametrize(
    "new, held, decision, key",
    [
        (term("2013", "2017"), [], "create", "Q1-1-2013-to-2017"),
        (term("2013"), [stored("2013-03-09", None)], "update", "Q1-1-2013"),
        (term("2013-03", "2017"), [stored("2013", None, OWN)], "update", "Q1-1-2013"),
        (term("2013", "2017"), [stored("2008", "2013")], "create", "Q1-1-2013-to-2017"),
        (term("2013", "2017"), [stored("2013", "2022")], "skip", None),
        (term("2013", "2017"), [stored("2010", "2015")], "skip", None),
        (term("2013"), [stored("2013", None), stored("2013", None)], "skip", None),
        (term(status="current"), [], "create", "Q1-1-undated"),
        (term(status="current"), [stored("2013", None)], "skip", None),
        (term(), [], "skip", None),
    ],
    ids=[
        "nothing-held",
        "one-that-agrees-on-a-year",
        "its-own-with-a-refined-date",
        "one-that-ended-before",
        "a-contradicting-end",
        "an-overlap",
        "several-that-agree",
        "undated-but-current",
        "undated-beside-another",
        "undated-and-over",
    ],
)
def test_a_term_is_only_written_where_it_cannot_be_a_doubtful_double(
    new: Term, held: list[Tenure], decision: str, key: str | None
) -> None:
    refs = reconcile([new], held)
    assert new.decision == decision
    assert [r.key for r in refs.values()] == ([key] if key else [])


@pytest.mark.parametrize(
    "loose, precise",
    [
        (term("2013", "2017"), term("2013-03-13", "2017-06-01")),
        (term(), term(status="current")),
    ],
    ids=["dated", "undated"],
)
def test_a_term_the_articles_give_twice_is_written_once(
    loose: Term, precise: Term
) -> None:
    assert list(reconcile([loose, precise], [])) == [1]
    assert loose.decision == "skip"


@pytest.mark.parametrize(
    "new, others, stale",
    [
        (term("2012"), [], True),
        (term("2012", status="unknown"), [], True),
        (term("2012", status="current"), [], True),
        (term("2012", "2015"), [], False),
        (term(end="2015"), [], False),
        (term("2019-06-29"), [], True),
        (term("2019-06-30"), [], False),
        (term("1950", status="current", kind=MEMBER), [], False),
        (term("1950", status="unknown", kind=MEMBER), [], False),
        (term("1950", kind=MEMBER), [], True),
        (term("2012", status="current", kind=SENIOR), [], False),
        (term("2012", status="current", kind="royal_household.officer"), [], True),
        (term("2012", status="current", kind="head_of_state"), [], True),
        (
            term("2012", status="current", kind="head_of_state"),
            [term(status="current", kind=SENIOR)],
            False,
        ),
        (
            term("2012", status="current", kind="head_of_state"),
            [term("2000", "2012", kind=SENIOR)],
            True,
        ),
    ],
    ids=[
        "ended-at-an-unknown-date",
        "unknown",
        "current",
        "with-an-end",
        "without-a-start",
        "just-too-old",
        "just-young-enough",
        "family-member",
        "family-member-who-died",
        "family-member-who-left",
        "senior-family-member",
        "court-officer",
        "president",
        "monarch",
        "head-of-state-once-senior-in-a-family",
    ],
)
def test_an_old_term_without_an_end_is_not_believed(
    new: Term, others: list[Term], stale: bool
) -> None:
    assert is_stale(new, datetime.date(2026, 6, 30), others) == stale


@pytest.mark.parametrize(
    "prop, value, problem, sent",
    [
        ("name", "Joe Borg", "", True),
        ("name", "joseph BORG", "", False),
        ("birthDate", "1956", "", False),
        ("birthDate", "1957", "", True),
        ("birthDate", "1957", "year not in quote", False),
        ("gender", "female", "", False),
        ("country", "Malta", "", True),
    ],
)
def test_articles_only_add_what_the_wikidata_item_lacks(
    prop: str, value: str, problem: str, sent: bool
) -> None:
    row = {
        "property": prop,
        "value": value,
        "problem": problem,
        "quote": "",
        "url": "https://en.wikipedia.org/w/index.php?oldid=1",
    }
    wikidata = {
        "name": [{"value": "Joseph Borg"}],
        "birthDate": [{"value": "1956-03-30"}],
        "gender": [{"value": "male"}],
    }
    assert bool(person_facts([row], wikidata)) == sent
