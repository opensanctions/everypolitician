from datetime import date
from typing import Any

import pytest

from pepkit.wikidata import WikiDate

GREGORIAN = "http://www.wikidata.org/entity/Q1985727"
JULIAN = "http://www.wikidata.org/entity/Q1985786"


def time(raw: str, precision: int, calendar: str = GREGORIAN) -> dict[str, Any]:
    return {"time": raw, "precision": precision, "calendarmodel": calendar}


@pytest.mark.parametrize(
    "value, text",
    [
        (time("+1952-10-07T00:00:00Z", 11), "1952-10-07"),
        (time("+1952-10-00T00:00:00Z", 10), "1952-10"),
        (time("+1952-00-00T00:00:00Z", 9), "1952"),
        (time("+0895-00-00T00:00:00Z", 9), "0895"),
        (time("+1952-00-00T00:00:00Z", 8), None),
        (time("-0044-03-15T00:00:00Z", 11), None),
        (time("+1952-10-07T00:00:00Z", 11, JULIAN), None),
        (time("+1952-02-30T00:00:00Z", 11), None),
        (time("+10000-00-00T00:00:00Z", 9), None),
        ("1952", None),
    ],
    ids=[
        "day",
        "month",
        "year",
        "early year",
        "decade",
        "before the common era",
        "julian",
        "impossible day",
        "five digit year",
        "not a time value",
    ],
)
def test_parse_keeps_the_stated_precision(value: Any, text: str | None) -> None:
    parsed = WikiDate.parse(value)
    assert (parsed.text if parsed else None) == text


@pytest.mark.parametrize(
    "text, first, last",
    [
        ("1952", date(1952, 1, 1), date(1952, 12, 31)),
        ("1952-02", date(1952, 2, 1), date(1952, 2, 29)),
        ("1953-02", date(1953, 2, 1), date(1953, 2, 28)),
        ("1952-10-07", date(1952, 10, 7), date(1952, 10, 7)),
    ],
)
def test_bounds_span_the_precision(text: str, first: date, last: date) -> None:
    day = WikiDate(text)
    assert (day.first_day, day.last_day) == (first, last)


@pytest.mark.parametrize("text", ["52", "1952-1", "1952-13", "1952-10-07T00"])
def test_text_must_be_a_year_month_or_day(text: str) -> None:
    with pytest.raises(ValueError):
        WikiDate(text)
