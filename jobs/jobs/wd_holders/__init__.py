"""Bring the people who hold or held a country's PEP positions from Wikidata into cadre."""

import argparse
import csv
import logging
import os
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from functools import partial
from itertools import batched
from pathlib import Path
from typing import Any, TextIO

from cadet import CadreClient, CadreError, Position
from pepkit.cadre.facts import ORIGIN, Facts
from pepkit.cadre.person import LINKS as BIOGRAPHY
from pepkit.cadre.publish import (
    Conflict,
    Write,
    namespace,
    prepare_person,
    prepare_tenure,
    wd_ref,
)
from pepkit.cadre.session import session
from pepkit.cadre.terms import LINKED
from pepkit.cadre.territories import areas_for, country_root
from pepkit.parallel import parallel_map
from pepkit.wikidata import Claim, Item, MissingLink, SparqlClient, WikidataClient
from pepkit.wikidata import label as label_of
from pepkit.wikidata.positions import generic_positions
from pepkit.wikidata.tenures import Appointment, holders_for, read_holders

log = logging.getLogger("jobs.wd_holders")

# cadre keeps no details of people who died, or were born, longer ago than this.
YEARS_AFTER_DEATH = 5
YEARS_AFTER_BIRTH = 120
# How many years a date less precise than a year can reach past the one it names.
SPANS = {8: 10, 7: 100, 6: 1000}
BATCH = 200
WORKERS = 8
UNASSESSED = (None, "unclassified")
DATES = (
    "startDate",
    "endDate",
    "date",
    "periodStart",
    "periodEnd",
    "electionDate",
)
COLUMNS = [
    "person_qid",
    "person",
    "person_id",
    "person_action",
    "position_qid",
    "position",
    "position_id",
    "position_type",
    "statement",
    "source",
    "start",
    "end",
    "period",
    "election",
    "role",
    "tenure_id",
    "decision",
    "reason",
]
Row = dict[str, Any]


def select(client: CadreClient, areas: set[int]) -> list[Position]:
    """List the positions in the territories whose holders cadre wants, by its own rules.

    One without a type is in scope for cadre until someone has assessed it, but its
    holders are not worth importing before that.
    """
    here = [
        p
        for p in client.all_positions()
        if p.territory_id in areas and any(r.namespace == "wikidata" for r in p.records)
    ]
    typed = [p for p in here if p.position_type_code not in UNASSESSED]
    scoped = parallel_map(lambda p: client.position_exposure(p.id).in_scope, typed)
    chosen = [p for p, wanted in zip(typed, scoped, strict=True) if wanted]
    log.info(
        "%d positions with a QID: %d without a type, %d out of scope, %d to process",
        len(here),
        len(here) - len(typed),
        len(typed) - len(chosen),
        len(chosen),
    )
    return chosen


@dataclass
class Offices:
    """The chosen positions, found by any QID that stands for them."""

    items: dict[str, Item] = field(default_factory=dict)
    positions: dict[str, Position] = field(default_factory=dict)

    def of(self, term: Appointment) -> tuple[Item, Position]:
        """Return an appointment's office, and the position cadre holds for it."""
        assert term.position.item
        item = term.position.item
        return item, self.positions[item.qid]


def load_offices(wd: WikidataClient, positions: Iterable[Position]) -> Offices:
    """Read the items of positions, leaving out what doesn't name a single office."""
    owners: dict[str, Position] = {}
    for position in positions:
        for record in position.records:
            if record.namespace == "wikidata":
                owners[record.key] = position
    found = Offices()
    ambiguous = set()
    for qid, item in wd.fetch_items(sorted(owners)).items():
        if {qid, item.qid} & generic_positions():
            log.warning("Skipped %s: generic position", qid)
            continue
        for key in (qid, item.qid):
            other = found.positions.setdefault(key, owners[qid])
            if other.id != owners[qid].id:
                ambiguous.add(item.qid)
        found.items[qid] = item
    for qid, item in list(found.items.items()):
        if item.qid in ambiguous:
            log.warning("Skipped %s: its item stands for several positions", qid)
            del found.items[qid]
    return found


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


def expired(item: Item, today: date) -> bool:
    """Tell whether cadre would delete what it is told about this person.

    Of contradictory dates, the latest counts.
    """
    for prop, years in (("P570", YEARS_AFTER_DEATH), ("P569", YEARS_AFTER_BIRTH)):
        days = [d for c in item.best(prop) if (d := _last_day(c))]
        if days:
            last = max(days)
            # The 29th of February counts as the 28th.
            day = min(today.day, 28) if today.month == 2 else today.day
            return last <= today.replace(year=today.year - years, day=day)
    return False


def fill_gaps(terms: Iterable[Appointment], offices: Offices) -> Iterator[Appointment]:
    """Drop what an office says of a holder whose own item covers it.

    The two sides mostly repeat each other, and cadre can't tell that they do where
    dates are missing.
    """
    terms = list(terms)
    stated = {offices.of(t)[1].id for t in terms if t.prop == "P39"}
    for term in terms:
        if term.prop == "P39" or offices.of(term)[1].id not in stated:
            yield term


def _values(facts: Facts, *props: str) -> str:
    return " | ".join(f["value"] for p in props for f in facts.get(p, []))


def describe(term: Appointment, offices: Offices) -> Row:
    item, position = offices.of(term)
    return {
        "person_qid": term.holder.qid,
        "person": label_of(term.holder),
        "position_qid": item.qid,
        "position": position.label,
        "position_id": position.id,
        "position_type": position.position_type_code,
        "statement": term.key,
        "source": term.prop,
    }


def refused(terms: Iterable[Appointment], offices: Offices, reason: str) -> list[Row]:
    return [
        {
            **describe(t, offices),
            "person_action": "skip",
            "decision": "skip",
            "reason": reason,
        }
        for t in terms
    ]


def import_person(
    client: CadreClient,
    wd: WikidataClient,
    author: int,
    offices: Offices,
    linked: dict[str, Item],
    write: bool,
    terms: list[Appointment],
) -> list[Row]:
    """Write one person and their terms, with a row for each term.

    Someone none of whose terms can be written is left alone.
    """
    try:
        person = prepare_person(client, wd, terms[0].holder)
    except (Conflict, MissingLink) as exc:
        return refused(terms, offices, str(exc))
    known = person.existing
    rows: list[Row] = []
    planned: list[tuple[Row, Write]] = []
    for term in terms:
        item, position = offices.of(term)
        row = describe(term, offices)
        rows.append(row)
        ref = client.ref(namespace(term.prop, ""), term.key)
        # Only says which position is meant. This job never writes one.
        office = Write(wd_ref(item.requested), {}, set(), ORIGIN, position.id)
        try:
            tenure, old = prepare_tenure(client, ref, term, person, office, linked)
        except Conflict as exc:
            row |= {"decision": "skip", "reason": str(exc)}
            continue
        facts = tenure.data["facts"]
        row |= {
            "start": _values(facts, "startDate"),
            "end": _values(facts, "endDate"),
            "period": "/".join(
                _values(facts, p) for p in ("periodStart", "periodEnd")
            ).strip("/"),
            "election": _values(facts, "electionDate"),
            "role": _values(facts, "role"),
            "tenure_id": old.id if old else None,
            "decision": "update" if old else "create",
            "reason": "" if any(p in facts for p in DATES) else "undated",
        }
        planned.append((row, tenure))
    action = "skip" if not planned else "update" if known else "create"
    if planned and write:
        try:
            person.send(client, author, "persons")
        except CadreError as exc:
            if exc.status not in (400, 409):
                raise
            return refused(terms, offices, exc.detail)
        for row, tenure in planned:
            try:
                row["tenure_id"] = tenure.send(client, author, "tenures")
            except CadreError as exc:
                if exc.status not in (400, 409):
                    raise
                row |= {"decision": "skip", "reason": exc.detail}
    for row in rows:
        row |= {"person_id": person.existing, "person_action": action}
    return rows


def run(
    client: CadreClient,
    wd: WikidataClient,
    service: SparqlClient,
    author: int,
    positions: list[Position],
    today: date,
    write: bool,
    out: TextIO,
) -> Counter[str]:
    """Import the holders of the positions in batches, reporting each as it is done."""
    report = csv.DictWriter(out, COLUMNS)
    report.writeheader()
    counts: Counter[str] = Counter()
    offices = load_offices(wd, positions)
    keys = {q for i in offices.items.values() for q in (i.requested, i.qid)}
    # What the offices say, by holder, so that a batch only reads the offices it needs.
    named: dict[str, set[str]] = defaultdict(set)
    for qid, item in offices.items.items():
        for claim in item.claims("P1308"):
            if claim.qid and claim.rank != "deprecated":
                named[claim.qid].add(qid)
    people = sorted(holders_for(wd, service, keys) | named.keys())
    log.info("%d offices, %d possible holders", len(offices.items), len(people))
    canonical = {i.qid: q for q, i in offices.items.items()}
    for batch in batched(people, BATCH):
        found = wd.fetch_items(batch)
        holders = [h for h in found.values() if not expired(h, today)]
        counts["holders too long ago"] += len(found) - len(holders)
        held = {q for h in holders for c in h.claims("P39") if (q := c.qid) in keys}
        held |= {o for h in holders for o in named.get(h.requested, ())}
        chosen = {canonical.get(q, q) for q in held if q}
        held_here = read_holders([offices.items[q] for q in sorted(chosen)], holders)
        terms: dict[str, list[Appointment]] = defaultdict(list)
        for position in held_here:
            for term in position.terms:
                terms[term.holder.qid].append(term)
        own = [list(fill_gaps(t, offices)) for t in terms.values()]
        linked = wd.fetch_items(
            sorted(
                {
                    q
                    for held_terms in own
                    for t in held_terms
                    for p in LINKED
                    for q in t.claim.qualifier_qids(p)
                }
            )
        )
        # One request for all, as each biography would otherwise ask for its own.
        wd.fetch_items(
            sorted({q for h in holders for p in BIOGRAPHY for q in h.qids(p)})
        )
        handle = partial(import_person, client, wd, author, offices, linked, write)
        for rows in parallel_map(handle, own, WORKERS):
            counts[f"persons {rows[0]['person_action']}"] += 1
            for row in rows:
                counts[f"tenures {row['decision']}"] += 1
                counts["tenures undated"] += row["reason"] == "undated"
                report.writerow(row)
        out.flush()
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("country", type=str.lower, help="Country code, such as mt")
    parser.add_argument("--limit", type=int, help="Read at most this many positions")
    parser.add_argument("--refresh", action="store_true", help="Refetch Wikidata")
    parser.add_argument("--write", action="store_true", help="Write to cadre")
    parser.add_argument("--output", type=Path, help="CSV report, stdout by default")
    args = parser.parse_args()
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required to inspect cadre")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    root = country_root(args.country)
    with session(args.refresh) as api:
        areas = {t.id for t in areas_for(root, api.territories).values()}
        positions = select(api.client, areas)[: args.limit]
        with (
            args.output.open("w", encoding="utf-8", newline="")
            if args.output
            else nullcontext(sys.stdout)
        ) as stream:
            counts = run(
                api.client,
                api.wd,
                api.service,
                api.author,
                positions,
                datetime.now(UTC).date(),
                args.write,
                stream,
            )
        log.info("%s: %s", args.country, dict(counts))
