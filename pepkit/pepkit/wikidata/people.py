"""Tell from an item whether it is a person, and whether they lived too long ago."""

from datetime import date

from pepkit.wikidata.dates import latest_day
from pepkit.wikidata.model import Item

HUMAN = "Q5"


def is_human(item: Item) -> bool:
    """Tell a person from the groups, characters and offices that links also reach."""
    return any(c.qid == HUMAN and c.rank != "deprecated" for c in item.claims("P31"))


def long_gone(item: Item, today: date, *, after_death: int, after_birth: int) -> bool:
    """Tell whether someone died, or else was born, at least so many years ago.

    For leaving out people a job has no use for. Of contradictory dates the latest
    counts, and someone without dates is never long gone.
    """
    for prop, years in (("P570", after_death), ("P569", after_birth)):
        days = [d for c in item.best(prop) if (d := latest_day(c.value))]
        if days:
            # The 29th of February counts as the 28th.
            day = min(today.day, 28) if today.month == 2 else today.day
            return max(days) <= today.replace(year=today.year - years, day=day)
    return False
