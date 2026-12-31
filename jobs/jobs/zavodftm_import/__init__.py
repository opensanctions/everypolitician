"""Copy the office-holders one zavod PEP crawler publishes into cadre."""

import argparse
import csv
import logging
import os
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, TextIO

from cadet import CadreClient, CadreError, PersonDetail, RecordRef
from followthemoney import model
from followthemoney.types import registry
from httpx2 import Client
from pepkit.cadre.client import connect
from pepkit.cadre.facts import Facts, write_record
from pepkit.cadre.records import lookup, wd_ref
from pepkit.cadre.report import csv_stream
from pepkit.cadre.terms import same_ends
from pepkit.parallel import parallel_map
from pepkit.requests import USER_AGENT
from rigour.dates import ended_before

from jobs.zavodftm_import.source import (
    Dataset,
    Entity,
    fetch_dataset,
    held_by_person,
)

log = logging.getLogger("jobs.zavodftm_import")

NAMESPACE = "zavod"
# cadre keeps no details of people who died, or were born, longer ago than this.
AFTER_DEATH = timedelta(days=5 * 365.25)
AFTER_BIRTH = timedelta(days=120 * 365.25)
# What cadre refuses or derives, and what is sent by other means than a fact.
OMITTED = {
    "topics",
    "status",
    "sourceUrl",
    "ethnicity",
    "religion",
    "pepRegimeId",
    "pepRuleId",
}
DERIVED = {"country", "subnationalArea"}
ENDS = ("endDate", "periodEnd")
COLUMNS = [
    "person_key",
    "person",
    "qid",
    "person_id",
    "person_action",
    "position_key",
    "position",
    "position_id",
    "occupancy",
    "start",
    "end",
    "period",
    "tenure_id",
    "decision",
    "reason",
]
Row = dict[str, Any]


@dataclass
class Office:
    """Where the tenures of a position go, or why they can't."""

    ref: RecordRef
    label: str
    id: int | None = None
    problem: str = ""


def zavod_ref(key: str) -> RecordRef:
    return RecordRef(namespace=NAMESPACE, key=key)


def refusal(exc: CadreError) -> str:
    """Return why cadre refused a write, or raise what is no refusal."""
    if exc.status not in (400, 409):
        raise exc
    return exc.detail


def build_facts(
    dataset: Dataset, entity: Entity, holder: Entity | None = None
) -> Facts:
    """Turn an entity's statements into facts that cite the page they came from."""
    schema = model[entity.schema]
    omitted = OMITTED | DERIVED if entity.schema == "Position" else OMITTED
    cited = entity.first("sourceUrl") or (holder and holder.first("sourceUrl"))
    facts: Facts = {}
    for name, statements in entity.props.items():
        prop = schema.get(name)
        if prop is None or prop.type == registry.entity or name in omitted:
            continue
        for statement in statements:
            value = prop.type.clean(statement.value, format=prop.format)
            if value is None:
                continue
            facts.setdefault(name, []).append(
                {
                    "value": value,
                    "original_value": statement.original,
                    "lang": statement.lang,
                    "source_url": cited or dataset.url,
                    "rank": "authority" if dataset.official else "web",
                    "origin": dataset.name,
                }
            )
    return facts


def send(
    client: CadreClient,
    author: int,
    resource: str,
    ref: RecordRef,
    body: dict[str, Any],
    dataset: Dataset,
    schema: str,
) -> int:
    managed = set(model[schema].properties)
    response, _ = write_record(
        client, author, resource, ref, body, managed, dataset.name
    )
    return int(response.json()["id"])


def place_office(
    client: CadreClient, author: int, dataset: Dataset, position: Entity, write: bool
) -> Office:
    """Find a position in cadre, or create it if its country says where it belongs."""
    qids = dataset.qids.get(position.id, [])
    if position.id in qids:
        qids = [position.id]
    ref = wd_ref(qids[0]) if len(qids) == 1 else zavod_ref(position.id)
    office = Office(ref, position.first("name") or position.id)
    if known := lookup(client.get_position, office.ref):
        office.id, office.label = known.id, known.label
        return office
    countries = position.values("country")
    if len(qids) > 1:
        office.problem = f"position has several QIDs: {', '.join(qids)}"
    elif position.values("subnationalArea"):
        office.problem = "position is subnational, and not in cadre"
    elif len(countries) != 1:
        office.problem = "position has no single country, and is not in cadre"
    else:
        territory = RecordRef(namespace="rigour", key=countries[0])
        if lookup(client.get_territory, territory) is None:
            office.problem = f"cadre has no territory {countries[0]}"
    if office.problem or not write:
        return office
    body = {"territory": territory, "facts": build_facts(dataset, position)}
    try:
        office.id = send(
            client, author, "positions", office.ref, body, dataset, "Position"
        )
    except CadreError as exc:
        office.problem = f"position refused: {refusal(exc)}"
    return office


def long_gone(person: Entity, now: datetime) -> bool:
    """Tell whether cadre would delete the person's details at once."""
    if deaths := person.values("deathDate"):
        return ended_before(min(deaths), now - AFTER_DEATH)
    births = person.values("birthDate")
    return bool(births) and ended_before(max(births), now - AFTER_BIRTH)


def held_qids(person: PersonDetail | None) -> set[str]:
    records = person.records if person else []
    return {r.key for r in records if r.namespace == "wikidata"}


def choose_qid(qids: list[str], own: PersonDetail | None) -> str | None:
    """Pick the QID that is certain to be the person's.

    Several mean that OpenSanctions merged Wikidata items, perhaps of namesakes. Then
    only the one cadre already has under the source's ID can be told to be right.
    """
    if len(qids) > 1:
        qids = [q for q in qids if q in held_qids(own)]
    return qids[0] if len(qids) == 1 else None


def qid_problem(
    person: Entity, qid: str, own: PersonDetail | None, other: PersonDetail | None
) -> str:
    """Say why a QID must not be attached, as a wrong merge is only split by hand.

    `own` is whom cadre has under the source's ID, and `other` under the QID.
    """
    if own and other and own.id != other.id:
        return f"{qid} is on person {other.id}"
    held = held_qids(own)
    if held and qid not in held:
        return f"has {', '.join(sorted(held))} in cadre, not {qid}"
    return ""


def describe(person: Entity, qids: list[str], term: Entity, office: Office) -> Row:
    return {
        "person_key": person.id,
        "person": person.first("name"),
        "qid": " ".join(qids),
        "position_key": office.ref.key,
        "position": office.label,
        "position_id": office.id,
        "occupancy": term.id,
        "start": term.first("startDate"),
        "end": term.first("endDate"),
        "period": "/".join(
            term.first(p) or "" for p in ("periodStart", "periodEnd")
        ).strip("/"),
    }


def import_person(
    client: CadreClient,
    author: int,
    dataset: Dataset,
    offices: dict[str, Office],
    now: datetime,
    write: bool,
    person: Entity,
    terms: list[Entity],
) -> list[Row]:
    """Write one person and their terms, with a row for each term.

    Someone none of whose terms can be written is left alone.
    """
    qids = dataset.qids.get(person.id, [])
    unknown = Office(zavod_ref(""), "", problem="the source lacks the position")
    placed = [(t, offices.get(t.first("post") or "", unknown)) for t in terms]
    rows = [describe(person, qids, term, office) for term, office in placed]

    def skip_all(reason: str) -> list[Row]:
        for row in rows:
            row |= {"person_action": "skip", "decision": "skip", "reason": reason}
        return rows

    if long_gone(person, now):
        return skip_all("died or was born too long ago")
    ref = zavod_ref(person.id)
    own = lookup(client.get_person, ref)
    qid = choose_qid(qids, own)
    other = lookup(client.get_person, wd_ref(qid)) if qid else None
    if qid:
        problem = qid_problem(person, qid, own, other)
    else:
        problem = f"several QIDs: {', '.join(qids)}" if qids else ""
    known = own or (None if problem else other)
    person_id = known.id if known else None

    planned: list[tuple[Row, Entity, Office, bool]] = []
    for row, (term, office) in zip(rows, placed, strict=True):
        old = lookup(client.get_tenure, zavod_ref(term.id))
        reason = office.problem
        if old and not reason and not same_ends(old, person_id, office.id):
            reason = f"would move tenure {old.id} to another person or position"
        row |= {"tenure_id": old.id if old else None, "reason": reason or problem}
        row["decision"] = "skip" if reason else "update" if old else "create"
        if not reason:
            planned.append((row, term, office, old is not None))
    if planned and write:
        facts = build_facts(dataset, person)
        # The source may state the very QID that is refused here.
        facts.pop("wikidataId", None)
        body: dict[str, Any] = {"facts": facts}
        if qid and not problem:
            cited = person.first("sourceUrl") or dataset.url
            facts["wikidataId"] = [
                {
                    "value": qid,
                    "lang": None,
                    "source_url": cited,
                    "rank": "research",
                    "origin": dataset.name,
                }
            ]
            body["same_as"] = [wd_ref(qid)]
        try:
            person_id = send(client, author, "persons", ref, body, dataset, "Person")
        except CadreError as exc:
            return skip_all(f"person refused: {refusal(exc)}")
        for row, term, office, exists in planned:
            body = {"facts": build_facts(dataset, term, person)}
            if not exists:
                body |= {"person": ref, "position": office.ref}
            # cadre reads the status from an end, and a crawler's `current` is a guess.
            if "ended" in term.values("status") and not any(map(term.first, ENDS)):
                body["status"] = "ended"
            try:
                row["tenure_id"] = send(
                    client,
                    author,
                    "tenures",
                    zavod_ref(term.id),
                    body,
                    dataset,
                    "Occupancy",
                )
            except CadreError as exc:
                row |= {"decision": "skip", "reason": refusal(exc)}
    action = "skip" if not planned else "update" if known else "create"
    for row in rows:
        row |= {"person_id": person_id, "person_action": action}
    return rows


def run(
    client: CadreClient,
    author: int,
    dataset: Dataset,
    now: datetime,
    write: bool,
    out: TextIO,
) -> Counter[str]:
    """Import everyone who holds an office in the dataset, reporting each term."""
    report = csv.DictWriter(out, COLUMNS)
    report.writeheader()
    counts: Counter[str] = Counter()
    used = {post for o in dataset.of("Occupancy") for post in o.values("post")}
    offices = {
        p.id: place_office(client, author, dataset, p, write)
        for p in dataset.of("Position")
        if p.id in used
    }

    def handle(group: list[tuple[Entity, list[Entity]]]) -> list[list[Row]]:
        return [
            import_person(client, author, dataset, offices, now, write, person, terms)
            for person, terms in group
        ]

    for group in parallel_map(handle, held_by_person(dataset)):
        for rows in group:
            counts[f"persons {rows[0]['person_action']}"] += 1
            for row in rows:
                counts[f"tenures {row['decision']}"] += 1
                report.writerow(row)
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", help="Name of a crawler, such as nz_parliament")
    parser.add_argument("--write", action="store_true", help="Write to cadre")
    parser.add_argument("--output", type=Path, help="CSV report, stdout by default")
    args = parser.parse_args()
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required to inspect cadre")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    headers = {"User-Agent": USER_AGENT}
    with Client(timeout=120, headers=headers, follow_redirects=True) as http:
        dataset = fetch_dataset(http, args.dataset)
    with connect() as client, csv_stream(args.output) as stream:
        author = client.get("me").json()["id"]
        counts = run(client, author, dataset, datetime.now(UTC), args.write, stream)
    log.info("%s: %s", dataset.name, dict(sorted(counts.items())))


if __name__ == "__main__":
    main()
