"""Bring the mayors and councillors of a country's municipalities into cadre, typed."""

import argparse
import csv
import logging
import os
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import timedelta
from itertools import batched
from pathlib import Path
from typing import Any, TextIO

from cadet import CadreClient, Position, Territory
from pepkit.cadre.records import aliases, by_qid, wd_ref
from pepkit.cadre.report import csv_stream
from pepkit.cadre.session import session
from pepkit.cadre.terms import position_facts
from pepkit.cadre.territories import areas_for, country_root
from pepkit.parallel import parallel_map
from pepkit.wikidata import QLEVER, SparqlClient, WikidataClient, label

log = logging.getLogger("jobs.wd_municipal")

# What each class of office is in cadre. Wikidata has one item per municipality for each.
OFFICES = {"Q382617": "government.head", "Q15113603": "legislature.member"}
COLUMNS = ["qid", "label", "type", "place", "territory", "decision", "cadre_id"]
AT_ONCE = 1000
# Each write is one short request, but others use cadre too.
WRITERS = 8


@dataclass
class Office:
    """One office on its way to cadre, with the reason if it can't go there."""

    qid: str
    type: str
    places: list[str]
    territory: Territory | None = None
    decision: str = "create"
    data: dict[str, Any] = field(default_factory=dict)


def discover(
    service: SparqlClient, country: str, kind: str, max_age: timedelta
) -> dict[str, list[str]]:
    """List the held offices of one class, each with the places it is the office of."""
    query = f"""SELECT DISTINCT ?item ?place WHERE {{
  ?item wdt:P31|wdt:P279 wd:{kind} ; wdt:P1001 ?place .
  ?place wdt:P17 wd:{country} .
  FILTER EXISTS {{ ?holder wdt:P39 ?item }}
}}"""
    found: defaultdict[str, set[str]] = defaultdict(set)
    for row in service.select(query, max_age):
        found[row["item"].qid].add(row["place"].qid)
    return {q: sorted(found[q]) for q in sorted(found, key=lambda q: int(q[1:]))}


def decide(
    found: dict[str, dict[str, list[str]]],
    areas: dict[str, Territory],
    positions: list[Position],
) -> list[Office]:
    """Place each office in its municipality, and refuse those that aren't plain.

    An office is plain if it is the only one of its class for one municipality. The
    others need a closer look than a rule can give.
    """
    known = by_qid(positions)
    taken = {(p.territory_id, p.position_type_code) for p in positions}
    offices = []
    for kind, items in found.items():
        shared = Counter(place for places in items.values() for place in places)
        for qid, places in items.items():
            office = Office(qid, OFFICES[kind], places)
            office.territory = areas.get(places[0]) if len(places) == 1 else None
            if qid in known:
                office.decision = "skip: in cadre"
            elif len(places) > 1:
                office.decision = "skip: several places"
            elif office.territory is None:
                office.decision = "skip: place not in cadre"
            elif office.territory.level.value != "municipal":
                office.decision = f"skip: {office.territory.level.value} place"
            elif shared[places[0]] > 1:
                office.decision = "skip: several offices for the place"
            elif (office.territory.id, office.type) in taken:
                office.decision = "skip: cadre has one for the place"
            offices.append(office)
    return offices


def describe(wd: WikidataClient, offices: list[Office]) -> Iterator[tuple[Office, str]]:
    """Add what Wikidata says of each office, and return it with its label."""
    for batch in batched(offices, AT_ONCE):
        items = wd.fetch_items([o.qid for o in batch])
        for office in batch:
            item = items.get(office.qid)
            name = label(item) if item else ""
            if office.decision == "create" and office.territory:
                facts = position_facts(item, aliases(item)) if item else {}
                if item is None or not facts.get("name"):
                    office.decision = "skip: no name"
                else:
                    office.data = {
                        "position_type_code": office.type,
                        "territory": wd_ref(office.places[0]),
                        "same_as": aliases(item),
                        "facts": facts,
                    }
                    if item.best("P576"):
                        office.data["status"] = "dissolved"
            yield office, name


def run(
    client: CadreClient,
    wd: WikidataClient,
    offices: list[Office],
    write: bool,
    out: TextIO,
) -> Counter[str]:
    """Create the offices, or only say what would be created, a row each."""

    def send(described: tuple[Office, str]) -> dict[str, Any]:
        office, name = described
        row = {
            "qid": office.qid,
            "label": name,
            "type": office.type,
            "place": " ".join(office.places),
            "territory": office.territory.label if office.territory else "",
            "decision": office.decision,
        }
        if write and office.decision == "create":
            response = client.write("positions", wd_ref(office.qid), office.data)
            row["cadre_id"] = response.json()["id"]
        return row

    report = csv.DictWriter(out, COLUMNS)
    report.writeheader()
    counts: Counter[str] = Counter()
    for row in parallel_map(send, describe(wd, offices), WRITERS):
        report.writerow(row)
        counts[f"{row['type']} {row['decision']}"] += 1
        if not sum(counts.values()) % 5000:
            log.info("%d of %d", sum(counts.values()), len(offices))
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("country", type=str.lower, help="Country code, such as fr")
    parser.add_argument("--write", action="store_true", help="Write to cadre")
    parser.add_argument("--output", type=Path, help="CSV report, stdout by default")
    args = parser.parse_args()
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required to inspect cadre")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    root = country_root(args.country)
    with session(False) as api:
        dump = SparqlClient(api.service.cache, api.service.http, QLEVER)
        found = {kind: discover(dump, root, kind, api.wd.max_age) for kind in OFFICES}
        areas = areas_for(root, api.territories)
        offices = decide(found, areas, list(api.client.all_positions()))
        log.info("%s: %d offices on Wikidata", args.country, len(offices))
        with csv_stream(args.output) as stream:
            counts = run(api.client, api.wd, offices, args.write, stream)
    for decision, count in sorted(counts.items()):
        log.info("%s: %d %s", args.country, count, decision)
