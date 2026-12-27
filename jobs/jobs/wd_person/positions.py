"""Collect a person's offices and terms before publishing any part of the import."""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cadet import CadreClient, NotFound, Tenure
from pepkit.cadre.evidence import write_evidence
from pepkit.cadre.facts import write_record
from pepkit.cadre.publish import (
    Conflict,
    Publication,
    Publisher,
    UnresolvedOffice,
    lookup,
    office_record,
    prepare,
    wd_ref,
)
from pepkit.cadre.publish import (
    namespace as statement_namespace,
)
from pepkit.cadre.terms import (
    LINKS,
    POSITION_FACTS,
    TENURE_FACTS,
    TENURE_NAMESPACE,
    same_ends,
    tenure_facts,
    vanished,
)
from pepkit.wikidata import Claim, Item, SparqlClient, WikidataClient
from pepkit.wikidata.diplomacy import Diplomacy
from pepkit.wikidata.positions import vocabulary
from pepkit.wikidata.tenures import Body, Research, from_person, person_offices

log = logging.getLogger("jobs.wd_person")
# Body types whose reviewed roles let a person's offices be published.
KINDS = ("io", "party", "soe")


@dataclass
class Offices:
    """Keep one position per canonical QID and one tenure per P39 statement."""

    positions: dict[str, dict[str, Any]] = field(default_factory=dict)
    tenures: dict[str, dict[str, Any]] = field(default_factory=dict)
    existing_ids: dict[str, int] = field(default_factory=dict)
    skipped_positions: set[str] = field(default_factory=set)
    skipped_statements: int = 0
    research: Research = field(default_factory=lambda: Research({}))
    publishers: dict[str, Publisher] = field(default_factory=dict)
    plans: dict[str, Publication] = field(default_factory=dict)
    namespaces: dict[str, str] = field(default_factory=dict)
    term_ids: dict[str, int] = field(default_factory=dict)

    def report(self, output: Path, person: Item) -> None:
        positions = {
            (q, k): w.existing
            for q, plan in self.plans.items()
            for k, w in plan.positions.items()
            if w.existing
        }
        positions.update({("", k): i for k, i in self.existing_ids.items()})
        for plan in self.plans.values():
            self.term_ids.update(
                {t.ref.key: t.existing for t in plan.tenures if t.existing}
            )
        write_evidence(
            output, person.qid, self.research, self.publishers, self.term_ids, positions
        )

    def skip(self, person: Item, claim: Claim, reason: str) -> None:
        self.skipped_statements += 1
        log.warning(
            "Skipped %s P39 %s (%s): %s",
            person.qid,
            claim.statement_id or "without ID",
            claim.qid or "without target",
            reason,
        )


def collect(
    client: CadreClient,
    wd: WikidataClient,
    person: Item,
    diplomacy: Diplomacy,
    service: SparqlClient | None = None,
) -> Offices:
    """Only expand appointments on existing, classified cadre bodies."""
    result = Offices()

    def resolve(item: Item) -> Body | None:
        old = lookup(client.get_body, wd_ref(item.qid))
        if not old or old.status.value != "active" or item.requested != item.qid:
            return None
        kind = old.body_type_code
        if kind not in KINDS:
            return None
        known = vocabulary(kind)
        reviewed = known.bodies.get(item.qid)
        if kind == "io" and reviewed is None:
            return None
        area = client.get_territory(old.territory_id)
        ns = "rigour" if kind == "io" else "wikidata"
        key = next((r.key for r in area.records if r.namespace == ns), None)
        if not key or (reviewed is not None and key != reviewed.scope):
            return None
        result.publishers[item.qid] = Publisher(
            "wd_" + kind,
            kind,
            "wikidata-" + kind + "-seat",
            {key: area},
            ns,
            known.alignments,
        )
        return Body(item, key, reviewed.roles if reviewed else known.roles)

    research = (
        from_person(wd, service, person, resolve, tuple(LINKS))
        if service
        else person_offices(wd, person, tuple(LINKS))
    )
    result.research = research
    for claim, reason in research.skipped:
        if claim.qid and reason != "invalid or missing statement ID":
            result.skipped_positions.add(claim.qid)
        result.skip(person, claim, reason)
    items = research.items
    missing = {
        q
        for t in research.appointments()
        for p in LINKS
        for q in t.claim.qualifier_qids(p)
    } - items.keys()
    if missing:
        items.update(wd.fetch_items(sorted(missing)))
    for q, body in research.bodies.items():
        if not body.offices:
            continue
        try:
            plan = prepare(client, wd, result.publishers[q], body, items, partial=True)
        except Conflict as exc:
            body.issue(q, str(exc))
            continue
        if any(reason.startswith("would reassign") for _, reason in body.issues):
            raise RuntimeError(f"Would reassign a tenure on {q}")
        if plan.tenures:
            result.plans[q] = plan
    known: dict[str, int | None] = {}
    holder = wd_ref(person.qid)
    for qid, position in research.standalone.items():
        requested = {
            t.claim.qid for t in position.terms if t.prop == "P39" and t.claim.qid
        }
        assert position.item
        item = max(
            [position.item, *(items[q] for q in sorted(requested))],
            key=lambda i: i.revision,
        )
        try:
            data, existing_id = office_record(client, item, requested, known, diplomacy)
        except UnresolvedOffice as exc:
            result.skipped_positions.add(qid)
            research.leads.append((qid, str(exc)))
            for t in position.terms:
                result.skip(person, t.claim, str(exc))
            continue
        result.positions[qid] = data
        if existing_id is not None:
            result.existing_ids[qid] = existing_id
        for t in position.terms:
            result.namespaces[t.key] = statement_namespace(t.prop, "")
            result.tenures[t.key] = {
                "person": holder,
                "position": wd_ref(qid),
                "facts": tenure_facts(t.source, t.claim, items),
            }
    return result


def check_tenures(
    client: CadreClient, person: Item, person_id: int | None, offices: Offices
) -> set[str]:
    """Protect shared tenures from reassignment and flag vanished P39s for review."""
    known: dict[str, Tenure] = {}
    if person_id is not None:
        known = {
            record.key: tenure
            for tenure in client.all_tenures(person=person_id)
            for record in tenure.records
            if record.namespace == TENURE_NAMESPACE
        }

    existing = set()
    for key, body in offices.tenures.items():
        ns = offices.namespaces.get(key, TENURE_NAMESPACE)
        tenure = known.get(key) if ns == TENURE_NAMESPACE else None
        if tenure is None:
            # A key missing on this person could already belong to another holder.
            try:
                tenure = client.get_tenure(client.ref(ns, key))
            except NotFound:
                continue
        position_id = offices.existing_ids.get(body["position"].key)
        if not same_ends(tenure, person_id, position_id):
            raise RuntimeError(f"P39 {key} would reassign tenure {tenure.id}")
        offices.term_ids[key] = tenure.id
        existing.add(key)

    # A skipped but still present statement has already been reported by collect.
    missing = vanished(set(known), [person], {"P39"})
    for key in sorted(missing):
        log.warning(
            "Review tenure %s: P39 %s disappeared or was deprecated, left intact",
            known[key].id,
            key,
        )
    log.info("%d previously imported P39s require review", len(missing))
    return existing


def publish_offices(
    client: CadreClient, offices: Offices, author: int, existing: set[str]
) -> None:
    """Write offices before their holders' terms, refreshing each source record."""
    for resource, namespace, records, managed, skipped in (
        (
            "positions",
            "wikidata",
            offices.positions,
            POSITION_FACTS,
            len(offices.skipped_positions),
        ),
        (
            "tenures",
            TENURE_NAMESPACE,
            offices.tenures,
            TENURE_FACTS,
            offices.skipped_statements,
        ),
    ):
        created = retired = 0
        for key, body in records.items():
            ref = client.ref(
                offices.namespaces.get(key, namespace)
                if resource == "tenures"
                else namespace,
                key,
            )
            response, count = write_record(
                client,
                author,
                resource,
                ref,
                body,
                managed,
                folded=resource == "tenures" and key in existing,
            )
            if resource == "positions":
                offices.existing_ids.setdefault(key, response.json()["id"])
            else:
                offices.term_ids[key] = response.json()["id"]
            created += int(response.status_code == 201)
            retired += count
        log.info(
            "%s: %d created, %d updated, %d skipped, %d facts retired",
            resource,
            created,
            len(records) - created,
            skipped,
            retired,
        )

    for plan in offices.plans.values():
        # Person and body already exist. Only write the requested person's terms.
        for write in plan.positions.values():
            write.send(client, author, "positions")
        for write in plan.tenures:
            write.send(client, author, "tenures")
