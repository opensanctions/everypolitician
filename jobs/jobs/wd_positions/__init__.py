"""Bring every Wikidata position of a country into cadre, typed if its class is clear."""

import argparse
import csv
import logging
import os
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any, TextIO

from cadet import CadreClient, RecordRef, Territory
from pepkit.cadre.facts import ORIGIN, Facts, write_record
from pepkit.cadre.publish import (
    BODY_FACTS,
    UnresolvedOffice,
    accredited,
    body_facts,
    office_record,
)
from pepkit.cadre.records import aliases, by_qid, lookup, wd_ref
from pepkit.cadre.report import csv_stream
from pepkit.cadre.session import session
from pepkit.cadre.terms import POSITION_FACTS
from pepkit.cadre.territories import KINGDOMS, country_root
from pepkit.llm import Inference
from pepkit.resolve import (
    BodyMention,
    Decision,
    OfficeMention,
    Plan,
    Resolver,
    Source,
    note,
)
from pepkit.wikidata import QLEVER, Item, SparqlClient, WikidataClient, label
from pepkit.wikidata.diplomacy import MISSION, SENT_BY, Diplomacy
from pepkit.wikidata.orgs import subclasses

from jobs.wd_positions.classes import class_types, classifier

log = logging.getLogger("jobs.wd_positions")

POSITION = "Q4164871"
# The organisation an office directs, else the one it is part of.
BODY_LINKS = ("P2389", "P361")
COLUMNS = [
    "qid",
    "label",
    "territory",
    "receiving_territory",
    "type",
    "body",
    "body_action",
    "decision",
    "cadre_id",
    "confidence",
    "likely",
    "reason",
]
DEFAULT_MODEL = "anthropic:claude-sonnet-5-6"
# Wikidata has names in dozens of languages, and most repeat each other.
MAX_NAMES = 10
SOURCE = Source(
    "wikidata",
    ORIGIN,
    """
The source is Wikidata. Each mention is an item of its own, with its names in several
languages. Items can be narrower than their label says: a description, or another name, may
limit one to a term, a chamber or a place. Never put two mentions in one group. Where one
item is an office and others are its numbered terms, only the office itself can be a
candidate that names no term.
""",
    descriptive=True,
)


def discover(service: SparqlClient, country: str, max_age: timedelta) -> list[str]:
    """List the held positions of a country, or with a jurisdiction in it when they name no country.

    A position nobody holds on Wikidata names no one to screen, so it is left out.
    Diplomats are listed for the country that sends them, not for the one that receives
    them, although their item mostly names that one.
    """
    # Items name the kingdom for Denmark's parliament and for the ambassadors it sends.
    names = [f"wd:{q}" for q in (country, KINGDOMS.get(country)) if q]
    own = " ".join(names)
    located = "\n  UNION\n  ".join(
        f"""{{ ?item wdt:P17 {name} }}
  UNION
  {{ ?item wdt:P1001 ?place . ?place wdt:P17 {name} .
     FILTER NOT EXISTS {{ ?item wdt:P17 ?other }} }}"""
        for name in names
    )
    sent = f"?item wdt:P31|wdt:P279 ?class . ?class wdt:P31 wd:{SENT_BY} ; wdt:P17 ?by"
    leads = f"?item wdt:P2389 ?m . ?m wdt:P31/wdt:P279* wd:{MISSION} ; wdt:P137 ?by"
    query = f"""SELECT DISTINCT ?item WHERE {{
  ?item wdt:P31/wdt:P279* wd:{POSITION} .
  FILTER EXISTS {{ ?holder wdt:P39 ?item }}
  {located}
  UNION {{ VALUES ?by {{ {own} }} {sent} }}
  UNION {{ VALUES ?by {{ {own} }} {leads} }}
  MINUS {{ {sent} . FILTER(?by NOT IN ({own.replace(" ", ", ")})) }}
  MINUS {{ {leads} . ?by wdt:P1082 ?n . FILTER(?by NOT IN ({own.replace(" ", ", ")})) }}
}}"""
    qids = {row["item"].qid for row in service.select(query, max_age)}
    return sorted(qids, key=lambda q: int(q[1:]))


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


def body_territory(
    item: Item, office: RecordRef, chain: Callable[[str], list[int]]
) -> RecordRef | None:
    """Return the territory for a new body, or None if it can't be the office's.

    An office can link to a body of another country, as a British bishop does to the
    Catholic Church. The body's own places only confirm or narrow the office's: they
    can also be where it has its seat or, for an embassy, the host country. `chain`
    returns a territory's id and those above it, or nothing for one cadre lacks.
    """
    home = chain(office.key)
    jurisdictions = {q: ids for q in item.qids("P1001") if (ids := chain(q))}
    if len(jurisdictions) == 1:
        ((qid, ids),) = jurisdictions.items()
        if home[0] in ids[1:]:
            return wd_ref(qid)
    places = [*jurisdictions.values(), *filter(None, map(chain, item.qids("P17")))]
    if places and not any(ids[0] in home or home[0] in ids for ids in places):
        return None
    return office


def mission_territories(
    client: CadreClient, diplomacy: Diplomacy, qid: str, sender: int | None
) -> dict[str, RecordRef] | None:
    """Return the two territories of a new mission, or None if `sender` doesn't run it.

    A mission lies in its diplomat's territory, the sending state, and never in the
    host country, which its item names.
    """
    try:
        found = accredited(client, diplomacy.missions[qid], {})
    except UnresolvedOffice:
        return None
    return found if client.get_territory(found["territory"]).id == sender else None


class Places:
    """The cadre territories behind Wikidata's places, read once each."""

    def __init__(self, client: CadreClient) -> None:
        self.client = client
        self._found: dict[str, Territory | None] = {}
        self._chains: dict[str, list[int]] = {}

    def get(self, qid: str) -> Territory | None:
        if qid not in self._found:
            self._found[qid] = lookup(self.client.get_territory, wd_ref(qid))
        return self._found[qid]

    def chain(self, qid: str) -> list[int]:
        """Return the id of a territory and of those above it, or nothing."""
        if qid not in self._chains:
            place = self.get(qid)
            ids = self._chains[qid] = []
            while place:
                ids.append(place.id)
                above = place.parent_id
                place = self.client.get_territory(above) if above else None
        return self._chains[qid]


@dataclass
class Office:
    """One position on its way to cadre, with its row in the report."""

    row: dict[str, Any]
    item: Item
    data: dict[str, Any]
    existing: int | None
    # The territory its mission is accredited to, if it sits in a new one.
    mission_receives: RecordRef | None = None
    # What to look for in cadre, unless it holds the QID already.
    mention: OfficeMention | None = None


def described(facts: Facts, label: str) -> dict[str, Any]:
    """Pass on what helps to recognise a thing: its other names and its description."""
    names = [f["value"] for prop in ("name", "alias") for f in facts.get(prop, [])]
    notes = [f"Description: {f['value']}" for f in facts.get("description", [])]
    others = [name for name in dict.fromkeys(names) if name != label]
    return {"aliases": others[:MAX_NAMES], "details": notes}


def accreditation(places: Places, ref: RecordRef) -> str:
    """Say who receives a diplomat, which tells apart what shares a sender and a name."""
    place = places.get(ref.key)
    return f"Accredited to: {place.label if place else ref.key}"


def office_mention(
    client: CadreClient,
    office: Office,
    target: Item | None,
    places: Places,
    diplomacy: Diplomacy,
) -> OfficeMention:
    """Say what an office is, with the body it sits in unless that can't be right."""
    ref = office.data["territory"]
    facts = office.data["facts"]
    name = label(office.item) or next(
        f["value"] for prop in ("name", "alias") for f in facts.get(prop, [])
    )
    mention = OfficeMention(
        name,
        territory=places.get(ref.key),
        id=office.item.qid,
        **described(facts, name),
    )
    if receiving := office.data.get("receiving_territory"):
        mention.details.append(accreditation(places, receiving))
    # A territory is never a body, whatever Wikidata says it directs.
    if target is None or places.get(target.qid):
        return mention
    office.row["body"] = target.qid
    receives: list[str] = []
    place: RecordRef | None
    if target.qid in diplomacy.missions:
        home = places.get(ref.key)
        sides = mission_territories(
            client, diplomacy, target.qid, home.id if home else None
        )
        place = ref if sides else None
        office.mission_receives = (sides or {}).get("receiving_territory")
        if office.mission_receives:
            receives.append(accreditation(places, office.mission_receives))
    else:
        place = body_territory(target, ref, places.chain)
    title = label(target)
    if lookup(client.get_body, wd_ref(target.qid)) is None:
        if place is None:
            office.row["body_action"] = "skip: in another territory"
            return mention
        if not title:
            office.row["body_action"] = "skip: no name"
            return mention
    mention.body = BodyMention(
        title,
        territory=places.get((place or ref).key),
        id=target.qid,
        **described(body_facts(target, ORIGIN), title),
    )
    mention.body.details += receives
    return mention


def action(decision: Decision) -> str:
    if decision.status == "found":
        return "link" if decision.remembered else "match"
    return "create" if decision.status == "new" else f"skip: {decision.status}"


def write_bodies(
    client: CadreClient,
    author: int,
    plan: Plan,
    items: dict[str, Item],
    receives: dict[str, RecordRef],
) -> None:
    """Create the bodies cadre lacks, untyped, and add the QID to those it matched."""
    for decision in plan.bodies:
        if decision.remembered or decision.thing is None:
            continue
        item = items[decision.wordings[0].key]
        data: dict[str, Any] = {
            "facts": body_facts(item, ORIGIN),
            "same_as": aliases(item),
        }
        if decision.status == "found":
            data["same_as"].append(decision.thing.ref)
            data["audit"] = {"note": note(decision)}
        else:
            key = str(decision.thing.territory.id)
            data["label"] = decision.thing.label
            data["territory"] = RecordRef(namespace="ep", key=key)
            if receiving := receives.get(item.qid):
                data["receiving_territory"] = receiving
        response, _ = write_record(
            client, author, "bodies", wd_ref(item.qid), data, BODY_FACTS
        )
        decision.thing.id = response.json()["id"]


def place(office: Office, plan: Plan) -> None:
    """Fill in what became of a new office: a match keeps all that cadre says of it."""
    assert office.mention is not None
    decision = plan.of(office.mention)
    body = plan.of(office.mention.body) if office.mention.body else None
    office.row |= {
        "decision": action(decision),
        "territory": office.data["territory"].key,
        "receiving_territory": receiving.key
        if (receiving := office.data.get("receiving_territory"))
        else "",
        "confidence": decision.confidence,
        "likely": " | ".join(f"{t.id}: {t.label}" for t in decision.likely),
        "reason": "; ".join([decision.reason, *decision.notes]),
    }
    if body:
        office.row["body_action"] = action(body)
    inside = body.thing if body else None
    if decision.status == "found" and decision.thing:
        office.row["cadre_id"] = decision.thing.id
        office.data["same_as"].append(decision.thing.ref)
        office.data["audit"] = {"note": note(decision)}
        del office.data["territory"]
        office.data.pop("receiving_territory", None)
        if decision.thing.body:
            inside = None
    elif office.item.best("P576"):
        office.data["status"] = "dissolved"
    if inside and body:
        office.data["body"] = wd_ref(body.wordings[0].key)


def run(
    client: CadreClient,
    wd: WikidataClient,
    resolver: Resolver,
    author: int,
    qids: list[str],
    offices: set[str],
    diplomacy: Diplomacy,
    classify: Callable[[Item], str | None],
    write: bool,
    out: TextIO,
) -> Counter[str]:
    """Match, create or refresh the positions and the bodies they sit in, a row each."""
    report = csv.DictWriter(out, COLUMNS)
    report.writeheader()
    counts: Counter[str] = Counter()
    items = wd.fetch_items(qids)
    linked = {c.qid for i in items.values() for p in BODY_LINKS for c in i.best(p)}
    targets = wd.fetch_items(sorted(q for q in linked if q))
    territories: dict[str, int | None] = {}
    places = Places(client)
    found: list[Office | dict[str, Any]] = []
    for qid in qids:
        row: dict[str, Any] = {"qid": qid}
        item = items.get(qid)
        try:
            if item is None:
                raise UnresolvedOffice("missing on Wikidata")
            row["label"] = label(item)
            data, existing = office_record(client, item, {qid}, territories, diplomacy)
        except UnresolvedOffice as exc:
            found.append({**row, "decision": f"skip: {exc}"})
            continue
        office = Office({**row, "cadre_id": existing}, item, data, existing)
        if existing is None:
            target = body_target(item, targets, offices)
            office.mention = office_mention(
                client, office, targets[target] if target else None, places, diplomacy
            )
        found.append(office)
    mentions = [o.mention for o in found if isinstance(o, Office) and o.mention]
    plan = resolver.resolve(mentions)
    if write:
        receives = {
            o.row["body"]: o.mission_receives
            for o in found
            if isinstance(o, Office) and o.mission_receives
        }
        known = {i.qid: i for i in targets.values()}
        write_bodies(client, author, plan, known, receives)
    for entry in found:
        if not isinstance(entry, Office):
            counts["skip"] += 1
            report.writerow(entry)
            continue
        if entry.mention:
            place(entry, plan)
            if entry.row["decision"] == "create" and (code := classify(entry.item)):
                entry.row["type"] = entry.data["position_type_code"] = code
        else:
            entry.row["decision"] = "update"
        decision = entry.row["decision"].partition(":")[0]
        if write and decision != "skip":
            response, _ = write_record(
                client,
                author,
                "positions",
                wd_ref(entry.item.qid),
                entry.data,
                POSITION_FACTS,
            )
            entry.row["cadre_id"] = response.json()["id"]
        counts[decision] += 1
        report.writerow(entry.row)
    return counts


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
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--output", type=Path, help="CSV report, stdout by default")
    args = parser.parse_args()
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required to inspect cadre")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    root = country_root(args.country)
    with session(args.refresh) as api, Inference(api.service.cache) as llm:
        dump = SparqlClient(api.service.cache, api.service.http, QLEVER)
        discovered = discover(dump, root, api.wd.max_age)
        known = set(by_qid(api.client.all_positions()))
        qids = pending(discovered, known, args.refresh)[: args.limit]
        log.info(
            "%s: %d positions on Wikidata, %d in cadre, %d to process",
            args.country,
            len(discovered),
            len(known & set(discovered)),
            len(qids),
        )
        types = class_types()
        above = subclasses(set(types), dump, api.wd.max_age)
        with csv_stream(args.output) as stream:
            counts = run(
                api.client,
                api.wd,
                Resolver(api.client, llm, args.model, SOURCE),
                api.author,
                qids,
                set(discovered),
                api.diplomacy,
                classifier(types, above),
                args.write,
                stream,
            )
        log.info("%s: %s", args.country, dict(counts))
