"""Collect biographies shared by Wikidata jobs."""

import logging

from followthemoney import model
from rigour.territories import get_territory_by_qid

from pepkit.cadre.facts import FactBuilder, Facts
from pepkit.wikidata import Claim, Item, MissingLink, WikidataClient
from pepkit.wikidata.people import is_human
from pepkit.wikidata.place import birthplace

log = logging.getLogger(__name__)
GENDERS = {"Q6581097": "male", "Q6581072": "female"}
LINKS = {
    "P735": "firstName",
    "P734": "lastName",
    "P1950": "lastName",
    "P5056": "fatherName",
    "P19": "birthPlace",
}
MANAGED = {
    "wikidataId",
    "name",
    "alias",
    "birthDate",
    "deathDate",
    "gender",
    "citizenship",
    "birthCountry",
    "middleName",
    *LINKS.values(),
}


def _is_middle(claim: Claim) -> bool:
    # Wikidata has no middle name: given names after the first carry an ordinal.
    ordinals = [s.text for s in claim.qualifiers("P1545")]
    return any(o is not None and o.isdecimal() and int(o) > 1 for o in ordinals)


def person_facts(wd: WikidataClient, item: Item) -> Facts:
    """Collect a complete source snapshot before any changes reach cadre."""
    if not is_human(item):
        return {}

    person = FactBuilder(model["Person"], item)
    person.labels("name", item.labels)
    person.labels("alias", item.aliases)
    if not person.facts:
        return {}

    person.add("wikidataId", item.qid)
    if item.requested != item.qid:
        person.add("wikidataId", item.requested, rank="deprecated")
    for prop, field in (("P569", "birthDate"), ("P570", "deathDate")):
        for claim in item.best(prop):
            if (value := claim.time) is not None:
                person.add(field, value, claim.reference_url)
    for claim in item.best("P21"):
        if (key := claim.qid) is not None and key in GENDERS:
            person.add("gender", GENDERS[key], claim.reference_url)
    for claim in item.best("P27"):
        if (key := claim.qid) is None:
            continue
        country = get_territory_by_qid(key)
        if country:
            person.add("citizenship", country.code, claim.reference_url)
        else:
            log.warning("Unknown citizenship %s for %s", key, item.qid)

    dates = person.facts.get("birthDate", [])
    birth = dates[0]["value"] if len(dates) == 1 else None
    linked = wd.fetch_items(key for prop in LINKS for key in item.qids(prop))
    for prop, field in LINKS.items():
        for claim in item.best(prop):
            if (key := claim.qid) is None:
                continue
            if key not in linked:
                raise MissingLink(f"Missing linked {prop} item {key}")
            source = claim.reference_url
            if field == "birthPlace":
                place = birthplace(wd, linked[key], birth)
                person.labels(field, place.labels.items(), source)
                if place.country:
                    person.add("birthCountry", place.country, source)
            elif prop == "P735" and _is_middle(claim):
                person.labels("middleName", linked[key].labels, source)
            else:
                person.labels(field, linked[key].labels, source)
    return person.facts
