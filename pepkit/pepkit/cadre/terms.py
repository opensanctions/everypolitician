"""Common Wikidata position and tenure evidence."""

import logging

from cadet import RecordRef, Tenure
from followthemoney import model

from pepkit.cadre.facts import ORIGIN, FactBuilder, Facts
from pepkit.wikidata import Claim, Item, statement_key
from pepkit.wikidata.dates import WikiDate
from pepkit.wikidata.tenures import capacity

log = logging.getLogger(__name__)
TENURE_NAMESPACE = "wikidata-p39"
DATES = {"P580": "startDate", "P582": "endDate", "P585": "date"}
LINKS = {"P768": "constituency", "P4100": "politicalGroup"}
# The fixed periods that a statement can belong to: a legislative term, else a cabinet.
PERIODS = ("P2937", "P5054")
ELECTION = "P2715"
# The qualifiers whose items `tenure_facts` reads, for callers to fetch.
LINKED = (*LINKS, *PERIODS, ELECTION)
# When a period began and ended, by what its item prefers to say.
PERIOD_STARTS = ("P580", "P571")
PERIOD_ENDS = ("P582", "P576")
POSITION_FACTS = {
    "wikidataId",
    "name",
    "alias",
    # Never sent, so that a refresh retires any that is stored: the text is in `notes`.
    "description",
    "notes",
    "inceptionDate",
    "dissolutionDate",
    "numberOfSeats",
}
TENURE_FACTS = {
    *DATES.values(),
    *LINKS.values(),
    "periodStart",
    "periodEnd",
    "electionDate",
    "role",
    "sourceUrl",
}


def position_facts(item: Item, redirects: list[RecordRef]) -> Facts:
    """Describe the office independently of its holders and exposure."""
    office = FactBuilder(model["Position"], item)
    office.labels("name", item.labels)
    office.labels("alias", item.aliases)
    office.labels("notes", item.descriptions)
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


def _sole_date(item: Item, props: tuple[str, ...]) -> tuple[WikiDate, str] | None:
    """Return the one date an item gives, with its citation, or None if it has several."""
    for prop in props:
        found = {c.date: c for c in reversed(item.best(prop)) if c.date}
        if found:
            if len(found) > 1:
                return None
            ((day, claim),) = found.items()
            return day, claim.reference_url or item.revision_url
    return None


def _sole_item(claim: Claim, prop: str, linked: dict[str, Item]) -> Item | None:
    """Return the item a qualifier names, or None if it names several."""
    snaks = claim.qualifiers(prop)
    return linked.get(snaks[0].qid or "") if len(snaks) == 1 else None


def period_dates(claim: Claim, linked: dict[str, Item]) -> dict[str, tuple[str, str]]:
    """Read when the legislative term or cabinet that a statement names began and ended.

    Many members have no dates of their own, only their term. A cabinet counts only for
    a statement that names no term. Returns `periodStart` and
    `periodEnd` values with their citations, each only if the term's item states it.
    A statement naming several gets none, nor does one that ended before its period
    began or began after it ended.
    """
    prop = next((p for p in PERIODS if claim.qualified(p)), None)
    item = _sole_item(claim, prop, linked) if prop else None
    if item is None:
        return {}
    start, end = _sole_date(item, PERIOD_STARTS), _sole_date(item, PERIOD_ENDS)
    starts = [s.date for s in claim.qualifiers("P580") if s.date]
    ends = [s.date for s in claim.qualifiers("P582") if s.date]
    if start:
        ends += [end[0]] if end else []
        if any(day.last_day < start[0].first_day for day in ends):
            return {}
    if end and any(day.first_day > end[0].last_day for day in starts):
        return {}
    sides = {"periodStart": start, "periodEnd": end}
    return {name: (d[0].text, d[1]) for name, d in sides.items() if d}


def tenure_facts(
    source_item: Item, claim: Claim, linked: dict[str, Item], origin: str = ORIGIN
) -> Facts:
    """Cite the holder statement for each qualifier, even for linked labels.

    `linked` holds the items of the `LINKED` qualifiers. The dates of a
    legislative term, cabinet or election cite its own item.
    """
    term = FactBuilder(model["Occupancy"], source_item, origin)
    source = claim.reference_url or source_item.revision_url
    for prop, name in DATES.items():
        for value in claim.dates(prop):
            term.add(name, value, source)
    for name, (value, cited) in period_dates(claim, linked).items():
        term.add(name, value, cited)
    election = _sole_item(claim, ELECTION, linked)
    if election:
        # An election with several rounds is over with the last.
        rounds = [(c.date, c) for c in election.best("P585") if c.date]
        if rounds:
            day, held = max(rounds, key=lambda r: r[0].last_day)
            cited = held.reference_url or election.revision_url
            term.add("electionDate", day.text, cited)
    if role := capacity(claim):
        term.add("role", role.capitalize(), source, lang="eng")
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
    """Check that a stored tenure joins the same person and position."""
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
