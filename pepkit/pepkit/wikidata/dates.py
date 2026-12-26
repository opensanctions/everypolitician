"""Read Wikidata dates at the precision their source stated."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from typing import Any, Self

# Wikidata precision codes for year, month and day, by length of the ISO prefix.
LENGTHS = {9: 4, 10: 7, 11: 10}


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
