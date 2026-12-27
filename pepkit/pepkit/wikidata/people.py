"""Tell from an item whether it is a person, and whether they lived too long ago."""

from datetime import date

from pepkit.wikidata.model import Claim, Item

HUMAN = "Q5"
# How many years a date less precise than a year can reach past the one it names.
SPANS = {8: 10, 7: 100, 6: 1000}


def is_human(item: Item) -> bool:
    """Tell a person from the groups, characters and offices that links also reach."""
    return any(c.qid == HUMAN and c.rank != "deprecated" for c in item.claims("P31"))


def _last_day(claim: Claim) -> date | None:
    """Return the last day a date can mean, however vague it is or old its calendar."""
    if claim.date:
        return claim.date.last_day
    value = claim.value
    if not isinstance(value, dict) or not isinstance(raw := value.get("time"), str):
        return None
    if raw.startswith("-"):
        return date.min
    year = int(raw[1:].partition("-")[0]) + SPANS.get(value.get("precision", 0), 0)
    return date(min(max(year, 1), 9999), 12, 31)


def long_gone(item: Item, today: date, *, after_death: int, after_birth: int) -> bool:
    """Tell whether someone died, or else was born, at least so many years ago.

    For leaving out people a job has no use for. Of contradictory dates the latest
    counts, and someone without dates is never long gone.
    """
    for prop, years in (("P570", after_death), ("P569", after_birth)):
        days = [d for c in item.best(prop) if (d := _last_day(c))]
        if days:
            # The 29th of February counts as the 28th.
            day = min(today.day, 28) if today.month == 2 else today.day
            return max(days) <= today.replace(year=today.year - years, day=day)
    return False
