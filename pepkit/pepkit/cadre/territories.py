"""Resolve country QIDs to active cadre territories and their subdivisions."""

from collections.abc import Iterable

from cadet import Territory
from rigour.territories import get_territory

from pepkit.cadre.records import by_qid

EU27 = [
    "at",
    "be",
    "bg",
    "hr",
    "cy",
    "cz",
    "dk",
    "ee",
    "fi",
    "fr",
    "de",
    "gr",
    "hu",
    "ie",
    "it",
    "lv",
    "lt",
    "lu",
    "mt",
    "nl",
    "pl",
    "pt",
    "ro",
    "sk",
    "si",
    "es",
    "se",
]

# Rigour's primary country can be the kingdom. Enterprises generally
# name the constituent country. Keep historical country aliases out.
COUNTRY_QIDS = {"dk": "Q35", "nl": "Q55"}
KINGDOMS = {"Q35": "Q756617", "Q55": "Q29999"}


def country_root(code: str) -> str:
    """Return the Wikidata QID that stands for a country in a job's searches."""
    country = get_territory(code)
    if not country or not country.qid:
        raise ValueError(f"No Wikidata country for {code}")
    return COUNTRY_QIDS.get(code, country.qid)


def with_subdivisions(root: int, territories: Iterable[Territory]) -> set[int]:
    """Return the ids of a territory and everything below it, for a job's scope.

    Pass only active territories to leave out dissolved units.
    """
    children: dict[int | None, list[int]] = {}
    for t in territories:
        children.setdefault(t.parent_id, []).append(t.id)
    ids = {root}
    queue = [root]
    while queue:
        found = [pk for pk in children.get(queue.pop(), []) if pk not in ids]
        ids.update(found)
        queue.extend(found)
    return ids


def countries(territories: Iterable[Territory]) -> list[str]:
    """Return the codes of the countries in cadre, for a job that runs on all of them."""
    return sorted(
        t.code
        for t in territories
        if t.code and t.is_country and t.status.value == "active" and by_qid([t])
    )


def areas_for(root: str, territories: Iterable[Territory]) -> dict[str, Territory]:
    """Map the QIDs of a country and its active cadre subdivisions to territories."""
    by_id = {t.id: t for t in territories if t.status.value == "active"}
    places = by_qid(by_id.values())
    if root not in places:
        raise ValueError(f"Missing country {root} in cadre, load territory_base")
    ids = with_subdivisions(places[root].id, by_id.values())
    return {k: t for k, t in places.items() if t.id in ids}


def country_qids(root: str, areas: dict[str, Territory]) -> set[str]:
    """Return the QIDs that name the country, including a kingdom cadre folds into it."""
    keys = {root}
    kingdom = KINGDOMS.get(root)
    if kingdom and kingdom in areas and areas[kingdom].id == areas[root].id:
        keys.add(kingdom)
    return keys
