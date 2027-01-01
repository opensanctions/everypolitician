"""Tell a position's type from its classes on Wikidata, where they leave no doubt."""

import csv
import re
from collections.abc import Callable, Mapping
from functools import cache
from pathlib import Path

from pepkit.wikidata import Item, label

CLASSES = Path(__file__).with_name("data") / "classes.csv"
# Wikidata often gives a deputy only the class of the office they deputise for.
DEPUTY = re.compile(
    r"\b(deput|vice|assist|under-?secretary|minister of state|state minister|adjoint"
    r"|adjunct|shadow|opposition|former|acting|pro tem)",
    re.IGNORECASE,
)
# The leaders of a chamber or a court are often classed as nothing but its members.
LEADER = re.compile(
    r"\b(speaker|pr[eé]sident|chair|chief|leader|secretary)", re.IGNORECASE
)
MEMBERS = {
    "legislature.member",
    "court.judge_apex",
    "court.judge_appeal",
    "court.judge_lower",
}
# Types whose own offices have such words in their names.
DEPUTIES = {
    "government.deputy_head",
    "government.deputy_minister",
    "legislature.office_holder",
    "party.deputy",
    "prosecution.deputy",
    "religious.deputy",
}


def class_types() -> dict[str, str | None]:
    """Read the reviewed classes: the type of each, or None if it mixes several."""
    with CLASSES.open(encoding="utf-8") as f:
        return {r["qid"]: r["position_type"] or None for r in csv.DictReader(f)}


def local_classes() -> set[str]:
    """Read the reviewed classes of offices that always belong below the country."""
    with CLASSES.open(encoding="utf-8") as f:
        return {r["qid"] for r in csv.DictReader(f) if r["local"]}


def contradicted(name: str, code: str) -> bool:
    """Tell if a position's name says it is another one than its class does."""
    if code in MEMBERS and LEADER.search(name):
        return True
    return code not in DEPUTIES and bool(DEPUTY.search(name))


def classifier(
    types: Mapping[str, str | None], above: Mapping[str, set[str]]
) -> Callable[[Item], str | None]:
    """Return a function that gives the type of an item, or None to leave it open.

    `position_alignment` never looks at a typed position again, so anything doubtful
    is left to it. `above` has the reviewed classes at or above each class. The most
    specific of them decide, and only if they agree.
    """

    # Thousands of positions share a few hundred combinations of classes.
    @cache
    def agreed(classes: frozenset[str]) -> str | None:
        found = {root for qid in classes for root in above.get(qid, ())}
        nearest = {
            types[a]
            for a in found
            if not any(a in above[b] and b not in above[a] for b in found)
        }
        return nearest.pop() if len(nearest) == 1 else None

    def classify(item: Item) -> str | None:
        code = agreed(frozenset([*item.qids("P31"), *item.qids("P279")]))
        return None if code and contradicted(label(item), code) else code

    return classify
