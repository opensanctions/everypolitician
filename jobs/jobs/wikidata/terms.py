"""Common Wikidata position and tenure evidence."""

import logging

from cadet import RecordRef, Tenure
from followthemoney import model
from pepkit.wikidata import Claim, Item, statement_key

from jobs.wikidata.facts import ORIGIN, FactBuilder, Facts

log = logging.getLogger(__name__)
TENURE_NAMESPACE = "wikidata-p39"
DATES = {"P580": "startDate", "P582": "endDate", "P585": "date"}
LINKS = {"P768": "constituency", "P4100": "politicalGroup"}
POSITION_FACTS = {
    "wikidataId",
    "name",
    "alias",
    "description",
    "inceptionDate",
    "dissolutionDate",
    "numberOfSeats",
}
TENURE_FACTS = {*DATES.values(), *LINKS.values(), "sourceUrl"}


def position_facts(item: Item, redirects: list[RecordRef]) -> Facts:
    """Describe the office independently of its holders and exposure."""
    office = FactBuilder(model["Position"], item)
    office.labels("name", item.labels)
    office.labels("alias", item.aliases)
    office.labels(
        "description",
        ((d["language"], d["value"]) for d in item.data["descriptions"].values()),
    )
    office.add("wikidataId", item.qid)
    for old in redirects:
        office.add("wikidataId", old.key, rank="deprecated")
    for prop, name in (("P571", "inceptionDate"), ("P576", "dissolutionDate")):
        for claim in item.best(prop):
            if (value := claim.time) is not None:
                office.add(name, value, claim.reference_url)
    for claim in item.best("P1342"):
        quantity = claim.value
        if isinstance(quantity, dict) and isinstance(
            amount := quantity.get("amount"), str
        ):
            seats = amount.removeprefix("+")
            if seats.isdecimal():
                office.add("numberOfSeats", seats, claim.reference_url)
    return office.facts


def tenure_facts(
    source_item: Item, claim: Claim, linked: dict[str, Item], origin: str = ORIGIN
) -> Facts:
    """Cite the holder statement for each qualifier, even for linked labels."""
    term = FactBuilder(model["Occupancy"], source_item, origin)
    source = claim.reference_url or source_item.revision_url
    for prop, name in DATES.items():
        for value in claim.dates(prop):
            term.add(name, value, source)
    for prop, name in LINKS.items():
        for qid in claim.qualifier_qids(prop):
            if qid in linked:
                term.labels(name, linked[qid].labels, source)
            else:
                log.warning("Missing %s item %s on %s", prop, qid, claim.statement_id)
    if not term.facts:
        term.add("sourceUrl", source, source)
    return term.facts


def same_ends(tenure: Tenure, person_id: int | None, position_id: int | None) -> bool:
    return (
        person_id is not None
        and position_id is not None
        and tenure.person_id == person_id
        and tenure.position_id == position_id
    )


def vanished(keys: set[str], items: list[Item], properties: set[str]) -> set[str]:
    """Report disappearances only when the source item has been refreshed."""
    owners = {q for item in items for q in (item.qid, item.requested)}
    present = {
        statement_key(c)
        for item in items
        for prop in properties
        for c in item.claims(prop)
        if c.rank != "deprecated"
    }
    return {k for k in keys if k.partition("-")[0] in owners and k not in present}
