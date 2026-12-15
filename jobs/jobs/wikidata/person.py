"""Collect biographies shared by Wikidata jobs."""

import logging

from followthemoney import model
from pepkit.wikidata import Item, WikidataClient
from rigour.territories import get_territory_by_qid

from jobs.wikidata import MissingLink
from jobs.wikidata.facts import FactBuilder, Facts
from jobs.wikidata.place import birthplace

log = logging.getLogger(__name__)
GENDERS = {"Q6581097": "male", "Q6581072": "female"}
LINKS = {"P735": "firstName", "P734": "lastName", "P19": "birthPlace"}
MANAGED = {
    "wikidataId",
    "name",
    "alias",
    "birthDate",
    "deathDate",
    "gender",
    "citizenship",
    "birthCountry",
    *LINKS.values(),
}


def person_facts(wd: WikidataClient, item: Item) -> Facts:
    """Collect a complete source snapshot before any changes reach cadre."""
    if not any(c.qid == "Q5" and c.rank != "deprecated" for c in item.claims("P31")):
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
            else:
                person.labels(field, linked[key].labels, source)
    return person.facts
