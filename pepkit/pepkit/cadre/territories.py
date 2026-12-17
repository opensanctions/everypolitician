"""Resolve country QIDs to active cadre territories and their subdivisions."""

from collections.abc import Iterable

from cadet import Territory
from rigour.territories import get_territory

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


def areas_for(root: str, territories: Iterable[Territory]) -> dict[str, Territory]:
    """Map the QIDs of a country and its active cadre subdivisions to territories."""
    by_id = {t.id: t for t in territories if t.status.value == "active"}
    places = {
        r.key: t for t in by_id.values() for r in t.records if r.namespace == "wikidata"
    }
    if root not in places:
        raise ValueError(f"Missing country {root} in cadre, load territory_base")
    ids = {places[root].id}
    while children := {t.id for t in by_id.values() if t.parent_id in ids} - ids:
        ids.update(children)
    return {k: t for k, t in places.items() if t.id in ids}


def country_qids(root: str, areas: dict[str, Territory]) -> set[str]:
    """Return the QIDs that name the country, including a kingdom cadre folds into it."""
    keys = {root}
    kingdom = KINGDOMS.get(root)
    if kingdom and kingdom in areas and areas[kingdom].id == areas[root].id:
        keys.add(kingdom)
    return keys
