"""Describe a person's birthplace using the geography at their birth."""

from calendar import monthrange
from dataclasses import dataclass

from normality import latinize_text
from rigour.territories import get_territory_by_qid

from pepkit.wikidata.client import MissingLink, WikidataClient
from pepkit.wikidata.model import Claim, Item


def _dated(claim: Claim) -> bool:
    qualifiers = claim.data.get("qualifiers", {})
    return "P580" in qualifiers or "P582" in qualifiers


def _last_day(prefix: str) -> str:
    """Expand a validated Wikidata date, including years before 1000."""
    if len(prefix) == 4:
        return prefix + "-12-31"
    if len(prefix) == 7:
        return f"{prefix}-{monthrange(int(prefix[:4]), int(prefix[5:]))[1]}"
    return prefix


def at_birth(item: Item, prop: str, birth: str | None) -> list[Claim]:
    """Prefer a dated assertion covering the birth over today's preferred value."""
    claims = [c for c in item.claims(prop) if c.rank != "deprecated"]
    if not any(_dated(c) for c in claims):
        return item.best(prop)
    if birth is None:
        return []
    start = birth + "0000-01-01"[len(birth) :]
    end = _last_day(birth)
    valid = []
    for claim in claims:
        if not _dated(claim):
            continue
        limits = claim.data["qualifiers"]
        starts = [Claim({"mainsnak": s}).time for s in limits.get("P580", [])]
        ends = [Claim({"mainsnak": s}).time for s in limits.get("P582", [])]
        if any(s is None or s + "0000-01-01"[len(s) :] > start for s in starts):
            continue
        if any(e is None or _last_day(e) < end for e in ends):
            continue
        valid.append(claim)
    return valid


def _names(item: Item, birth: str | None) -> dict[str, str]:
    historical = {
        claim.value["language"]: claim.value["text"]
        for claim in at_birth(item, "P1448", birth)
        if _dated(claim) and isinstance(claim.value, dict)
    }
    if not historical:
        return dict(item.labels)
    # A dated local name may have no English counterpart. Use the local script
    # to produce a Latin spelling instead of attaching a present-day city name.
    for native in item.best("P1705"):
        if isinstance(native.value, dict):
            local = historical.get(native.value["language"])
            if local:
                historical.setdefault("en", latinize_text(local))
                break
    return historical


@dataclass
class Birthplace:
    """Labels for a birthplace, and the country it lay in at the time of birth."""

    labels: dict[str, str]
    country: str | None


def birthplace(wd: WikidataClient, place: Item, birth: str | None) -> Birthplace:
    """Include one administrative parent in the label and return the country separately."""
    territory = get_territory_by_qid(place.qid)
    if territory and territory.is_country:
        return Birthplace({}, territory.code)

    parents = {c.qid for c in at_birth(place, "P131", birth) if c.qid}
    parent = None
    if len(parents) == 1:
        key = parents.pop()
        territory = get_territory_by_qid(key)
        if key != place.qid and not (territory and territory.is_country):
            parent = wd.fetch_item(key)
            if parent is None:
                raise MissingLink(f"Missing administrative parent {key}")

    # A building often has only an undated country. Its city can carry the
    # historical borders needed to interpret that assertion.
    locations = [place] if parent is None else [place, parent]
    dated_locations = [
        item
        for item in locations
        if any(_dated(c) for c in item.claims("P17") if c.rank != "deprecated")
    ]
    countries = {
        c.qid
        for item in dated_locations or locations
        for c in at_birth(item, "P17", birth)
        if c.qid
    }
    country = get_territory_by_qid(countries.pop()) if len(countries) == 1 else None
    labels = _names(place, birth)
    if parent:
        parent_names = _names(parent, birth)
        for lang, label in labels.items():
            city = parent_names.get(lang)
            if city and city != label:
                labels[lang] = f"{label}, {city}"
    return Birthplace(labels, country.code if country else None)
