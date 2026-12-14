"""Describe a person's birthplace using the geography at their birth."""

from collections.abc import Iterator
from dataclasses import dataclass

from normality import latinize_text
from pepkit.wikidata import Claim, Item, WikidataClient
from rigour.dates import prefix_interval
from rigour.territories import get_territory_by_qid


def dated(claim: Claim) -> bool:
    qualifiers = claim.data.get("qualifiers", {})
    return "P580" in qualifiers or "P582" in qualifiers


def at_birth(item: Item, prop: str, birth: str | None) -> list[Claim]:
    """Prefer a dated assertion covering the birth over today's preferred value."""
    claims = [c for c in item.claims(prop) if c.rank != "deprecated"]
    if not any(dated(c) for c in claims):
        return item.best(prop)
    if birth is None:
        return []
    when = prefix_interval(birth)
    valid = []
    for claim in claims:
        if not dated(claim):
            continue
        limits = claim.data["qualifiers"]
        starts = [Claim({"mainsnak": s}).time for s in limits.get("P580", [])]
        ends = [Claim({"mainsnak": s}).time for s in limits.get("P582", [])]
        if any(s is None or prefix_interval(s).start > when.start for s in starts):
            continue
        if any(e is None or prefix_interval(e).end < when.end for e in ends):
            continue
        valid.append(claim)
    return valid


def names(item: Item, birth: str | None) -> dict[str, str]:
    historical = {
        claim.value["language"]: claim.value["text"]
        for claim in at_birth(item, "P1448", birth)
        if dated(claim) and isinstance(claim.value, dict)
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
    labels: dict[str, str]
    country: str | None


def birthplace(wd: WikidataClient, place: Item, birth: str | None) -> Birthplace:
    """Include one administrative parent and the country when unambiguous."""
    parents = {c.qid for c in at_birth(place, "P131", birth) if c.qid}
    parent = None
    if len(parents) == 1:
        key = parents.pop()
        territory = get_territory_by_qid(key)
        if key != place.qid and not (territory and territory.is_country):
            parent = wd.fetch_item(key)
            if parent is None:
                raise RuntimeError(f"Missing administrative parent {key}")

    # A building often has only an undated country. Its city can carry the
    # historical borders needed to interpret that assertion.
    locations = [place] if parent is None else [place, parent]
    dated_locations = [
        item
        for item in locations
        if any(dated(c) for c in item.claims("P17") if c.rank != "deprecated")
    ]
    countries = {
        c.qid
        for item in dated_locations or locations
        for c in at_birth(item, "P17", birth)
        if c.qid
    }
    country = get_territory_by_qid(countries.pop()) if len(countries) == 1 else None
    labels = names(place, birth)
    parent_names = names(parent, birth) if parent else {}

    def parts(lang: str, label: str) -> Iterator[str]:
        yield label
        city = parent_names.get(lang)
        if city and city != label:
            yield city
        if country:
            # Use a familiar short form such as SU only where rigour knows it.
            short = country.code[:2]
            yield (short if short in country.codes else country.code).upper()

    return Birthplace(
        {lang: ", ".join(parts(lang, label)) for lang, label in labels.items()},
        country.code if country else None,
    )
