from datetime import date

import pytest

from pepkit.wikidata import Item
from pepkit.wikidata.people import is_human, long_gone
from tests.cadre.factories import Row, claim, entity, link, when

TODAY = date(2026, 12, 27)
UNKNOWN: Row = {"mainsnak": {"snaktype": "somevalue"}, "rank": "normal"}


@pytest.mark.parametrize(
    ("classes", "expected"),
    [
        ([link("Q5")], True),
        ([link("Q5"), link("Q1", "preferred")], True),
        ([link("Q5", "deprecated")], False),
        ([link("Q43229")], False),
        ([], False),
    ],
    ids=["human", "beside a preferred class", "deprecated", "organisation", "none"],
)
def test_a_human_has_the_class_at_any_valid_rank(
    classes: list[Row], expected: bool
) -> None:
    assert is_human(Item("Q1", entity("Q1", "Someone", P31=classes))) is expected


@pytest.mark.parametrize(
    ("claims", "expected"),
    [
        ({"P570": [when("2021-12-27")]}, True),
        ({"P570": [when("2021-12-28")]}, False),
        ({"P570": [when("2021-01-01", 9)]}, False),
        ({"P570": [when("1990-01-01"), when("2025-01-01")]}, False),
        ({"P569": [when("1906-12-27")]}, True),
        ({"P569": [when("1906-12-28")]}, False),
        ({"P569": [when("1800-01-01")], "P570": [when("2025-01-01")]}, False),
        ({"P570": [claim({"time": "+1590-00-00T00:00:00Z", "precision": 7})]}, True),
        ({"P570": [UNKNOWN]}, False),
        ({"P569": [when("1800-01-01")], "P570": [UNKNOWN]}, True),
        ({}, False),
    ],
    ids=[
        "died-that-long-ago",
        "died-a-day-later",
        "died-in-a-year-not-fully-that-long-ago",
        "latest-of-two-deaths",
        "born-that-long-ago",
        "born-a-day-later",
        "a-known-death-counts-before-birth",
        "died-in-a-past-century",
        "died-unknown-when",
        "died-unknown-when-but-born-long-ago",
        "no-dates",
    ],
)
def test_long_gone_counts_from_the_last_day_a_date_can_mean(
    claims: dict[str, list[Row]], expected: bool
) -> None:
    person = Item("Q1", entity("Q1", "Someone", **claims))
    assert long_gone(person, TODAY, after_death=5, after_birth=120) is expected
