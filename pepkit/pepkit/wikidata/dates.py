"""Read Wikidata dates at the precision their source stated."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from typing import Any, Self

# Wikidata precision codes for year, month and day, by length of the ISO prefix.
LENGTHS = {9: 4, 10: 7, 11: 10}
# How many years a decade, century or millennium can reach past the year it is stored as.
SPANS = {8: 10, 7: 100, 6: 1000}


@dataclass(frozen=True, order=True)
class WikiDate:
    """A Gregorian date known to the year, month or day.

    `text` is the ISO prefix, such as `1952` or `1952-10`. Two prefixes compare
    as strings when cut to the shorter length, which is how callers decide that
    one date falls within another.
    """

    text: str

    def __post_init__(self) -> None:
        if len(self.text) not in LENGTHS.values():
            raise ValueError(f"Not a year, month or day: {self.text!r}")
        date.fromisoformat(self.text + "0000-01-01"[len(self.text) :])

    @classmethod
    def parse(cls, value: Any) -> Self | None:
        """Read a time value, keeping only Gregorian dates of the Common Era."""
        if not isinstance(value, dict):
            return None
        raw = value.get("time")
        if not isinstance(raw, str) or not raw.startswith("+"):
            return None
        if not value.get("calendarmodel", "").endswith("/Q1985727"):
            return None
        length = LENGTHS.get(value.get("precision", 0))
        if length is None or raw[5:6] != "-":
            return None
        try:
            return cls(raw[1 : length + 1])
        except ValueError:
            return None

    @property
    def first_day(self) -> date:
        return date.fromisoformat(self.text + "0000-01-01"[len(self.text) :])

    @property
    def last_day(self) -> date:
        year, month = int(self.text[:4]), int(self.text[5:7] or 12)
        if len(self.text) == 10:
            return date.fromisoformat(self.text)
        return date(year, month, monthrange(year, month)[1])

    def __str__(self) -> str:
        return self.text


def latest_day(value: Any) -> date | None:
    """Return the last day a time value can mean, however vague it is or old its calendar.

    For telling that something is long over, where erring late is safe. A fact takes a
    `WikiDate`, which only reads exact Gregorian dates. Any day before the Common Era
    is `date.min`, and one that could be any time at all is `date.max`.
    """
    if (day := WikiDate.parse(value)) is not None:
        return day.last_day
    if not isinstance(value, dict) or not isinstance(raw := value.get("time"), str):
        return None
    if raw.startswith("-"):
        return date.min
    precision = value.get("precision", 0)
    if precision < min(SPANS):
        return date.max
    # A Julian day keeps only its year, as it is some days off the Gregorian one.
    year = int(raw[1:].partition("-")[0]) + SPANS.get(precision, 0)
    return date(min(max(year, 1), 9999), 12, 31)
