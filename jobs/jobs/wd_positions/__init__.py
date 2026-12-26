"""Import every Wikidata position of a country, untyped, as material for alignment."""

import argparse
import csv
import logging
import os
import sys
from collections import Counter
from collections.abc import Iterable
from contextlib import nullcontext
from datetime import timedelta
from pathlib import Path
from typing import Any, TextIO

from cadet import CadreClient, RecordRef
from pepkit.cadre.facts import ORIGIN, write_record
from pepkit.cadre.publish import (
    BODY_FACTS,
    UnresolvedOffice,
    aliases,
    body_facts,
    lookup,
    office_record,
    wd_ref,
)
from pepkit.cadre.session import session
from pepkit.cadre.terms import POSITION_FACTS
from pepkit.cadre.territories import country_root
from pepkit.wikidata import QLEVER, Item, SparqlClient, WikidataClient, label

log = logging.getLogger("jobs.wd_positions")

POSITION = "Q4164871"
# The organisation an office directs, else the one it is part of.
BODY_LINKS = ("P2389", "P361")
COLUMNS = ["qid", "label", "territory", "body", "body_action", "decision", "cadre_id"]


def discover(service: SparqlClient, country: str, max_age: timedelta) -> list[str]:
    """List the held positions of a country, or with a jurisdiction in it when they name no country.

    A position nobody holds on Wikidata names no one to screen, so it is left out.
    """
    query = f"""SELECT DISTINCT ?item WHERE {{
  ?item wdt:P31/wdt:P279* wd:{POSITION} .
  FILTER EXISTS {{ ?holder wdt:P39 ?item }}
  {{ ?item wdt:P17 wd:{country} }}
  UNION
  {{ ?item wdt:P1001 ?place . ?place wdt:P17 wd:{country} .
     FILTER NOT EXISTS {{ ?item wdt:P17 ?other }} }}
}}"""
    qids = {row["item"].qid for row in service.select(query, max_age)}
    return sorted(qids, key=lambda q: int(q[1:]))


def imported(client: CadreClient) -> set[str]:
    """Return the QIDs cadre already holds a position for."""
    return {
        r.key
        for position in client.all_positions()
        for r in position.records
        if r.namespace == "wikidata"
    }


def organisation(item: Item) -> bool:
    """Tell an organisation from the orders, rank groups, states and towns links reach.

    A headquarters or a parent organisation marks an organisation; a population marks
    a place, since a mayor's office "directs" its town.
    """
    return bool(
        (item.best("P159") or item.best("P749"))
        and not item.best("P1082")
        and not item.claims("P279")
    )


def body_target(item: Item, targets: dict[str, Item], offices: set[str]) -> str | None:
    """Pick the one organisation an office sits in, if Wikidata names exactly one."""
    for prop in BODY_LINKS:
        qids = {c.qid for c in item.best(prop) if c.qid}
        if not qids:
            continue
        qid = qids.pop() if len(qids) == 1 else None
        target = targets.get(qid) if qid else None
        if qid is None or target is None or qid in offices or not organisation(target):
            return None
        return qid
    return None


def run(
    client: CadreClient,
    wd: WikidataClient,
    author: int,
    qids: list[str],
    offices: set[str],
    write: bool,
    out: TextIO,
) -> Counter[str]:
    """Create or refresh the positions and the bodies they sit in, one row each."""
    report = csv.DictWriter(out, COLUMNS)
    report.writeheader()
    counts: Counter[str] = Counter()
    items = wd.fetch_items(qids)
    linked = {c.qid for i in items.values() for p in BODY_LINKS for c in i.best(p)}
    targets = wd.fetch_items(sorted(q for q in linked if q))
    territories: dict[str, int | None] = {}
    bodies: dict[str, int | None] = {}

    def territory(qid: str) -> bool:
        if qid not in territories:
            found = lookup(client.get_territory, wd_ref(qid))
            territories[qid] = found.id if found else None
        return territories[qid] is not None

    for qid in qids:
        row: dict[str, Any] = {"qid": qid}
        item = items.get(qid)
        try:
            if item is None:
                raise UnresolvedOffice("missing on Wikidata")
            row["label"] = label(item)
            data, existing = office_record(client, item, {qid}, territories)
        except UnresolvedOffice as exc:
            row["decision"] = f"skip: {exc}"
            counts["skip"] += 1
            report.writerow(row)
            continue
        row["cadre_id"] = existing
        if existing is None:
            row["territory"] = data["territory"].key
            if item.best("P576"):
                data["status"] = "dissolved"
            target = body_target(item, targets, offices)
            # A territory is never a body, whatever Wikidata says it directs.
            if target and not territory(target):
                row["body"] = target
                row["body_action"] = plan_body(
                    client, author, targets[target], data["territory"], bodies, write
                )
                if row["body_action"] != "skip: no name":
                    data["body"] = wd_ref(target)
        row["decision"] = "update" if existing else "create"
        if write:
            response, _ = write_record(
                client, author, "positions", wd_ref(item.qid), data, POSITION_FACTS
            )
            row["cadre_id"] = response.json()["id"]
        counts[row["decision"]] += 1
        report.writerow(row)
    return counts


def plan_body(
    client: CadreClient,
    author: int,
    item: Item,
    territory: RecordRef,
    bodies: dict[str, int | None],
    write: bool,
) -> str:
    """Link a body cadre holds, or create it untyped in the office's territory."""
    if item.qid not in bodies:
        found = lookup(client.get_body, wd_ref(item.qid))
        bodies[item.qid] = found.id if found else None
    if bodies[item.qid] is not None:
        return "link"
    facts = body_facts(item, ORIGIN)
    if not facts.get("name"):
        return "skip: no name"
    data = {
        "label": label(item) or None,
        "territory": territory,
        "facts": facts,
        "same_as": aliases(item),
    }
    bodies[item.qid] = 0
    if write:
        response, _ = write_record(
            client, author, "bodies", wd_ref(item.qid), data, BODY_FACTS
        )
        bodies[item.qid] = response.json()["id"]
    return "create"


def pending(discovered: Iterable[str], known: set[str], refresh: bool) -> list[str]:
    return [q for q in discovered if refresh or q not in known]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("country", type=str.lower, help="Country code, such as de")
    parser.add_argument("--limit", type=int, help="Import at most this many positions")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Refetch Wikidata and refresh positions cadre already holds",
    )
    parser.add_argument("--write", action="store_true", help="Write to cadre")
    parser.add_argument("--output", type=Path, help="CSV report, stdout by default")
    args = parser.parse_args()
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required to inspect cadre")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    root = country_root(args.country)
    with session(args.refresh) as api:
        dump = SparqlClient(api.service.cache, api.service.http, QLEVER)
        discovered = discover(dump, root, api.wd.max_age)
        known = imported(api.client)
        qids = pending(discovered, known, args.refresh)[: args.limit]
        log.info(
            "%s: %d positions on Wikidata, %d in cadre, %d to process",
            args.country,
            len(discovered),
            len(known & set(discovered)),
            len(qids),
        )
        with (
            args.output.open("w", encoding="utf-8", newline="")
            if args.output
            else nullcontext(sys.stdout)
        ) as stream:
            counts = run(
                api.client,
                api.wd,
                api.author,
                qids,
                set(discovered),
                args.write,
                stream,
            )
        log.info("%s: %s", args.country, dict(counts))
