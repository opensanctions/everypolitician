"""Resolve a complete body against cadre before writing any part of it."""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from itertools import combinations
from typing import Any

from cadet import CadreClient, NotFound, PositionDetail, RecordRef, Territory
from followthemoney import model
from pepkit.leadership import Body, Office, Term, label
from pepkit.wikidata import Item, WikidataClient

from jobs.wikidata import MissingLink
from jobs.wikidata.facts import ORIGIN, FactBuilder, Facts, write_record
from jobs.wikidata.person import MANAGED, person_facts
from jobs.wikidata.terms import (
    POSITION_FACTS,
    TENURE_FACTS,
    TENURE_NAMESPACE,
    position_facts,
    same_ends,
    tenure_facts,
    vanished,
)


@dataclass(frozen=True)
class Publisher:
    source: str
    body_type: str
    seat_namespace: str
    areas: dict[str, Territory]
    territory_namespace: str = "wikidata"

    def term_ref(self, term: Term) -> RecordRef:
        ns = TENURE_NAMESPACE if term.person_side else self.seat_namespace
        return RecordRef(namespace=ns, key=term.key)


BODY_FACTS = {
    "wikidataId",
    "name",
    "alias",
    "description",
    "website",
    "incorporationDate",
}


def wd_ref(key: str) -> RecordRef:
    return RecordRef(namespace="wikidata", key=key)


def aliases(item: Item) -> list[RecordRef]:
    return [wd_ref(item.requested)] if item.requested != item.qid else []


def lookup[T](get: Callable[[RecordRef], T], ref: RecordRef) -> T | None:
    try:
        return get(ref)
    except NotFound:
        return None


class Conflict(Exception):
    """The evidence cannot be applied without a human decision."""


def body_facts(item: Item, source: str) -> Facts:
    facts = FactBuilder(model["Organization"], item, source)
    facts.labels("name", item.labels)
    facts.labels("alias", item.aliases)
    facts.labels(
        "description",
        ((d["language"], d["value"]) for d in item.data["descriptions"].values()),
    )
    facts.add("wikidataId", item.qid)
    for old in aliases(item):
        facts.add("wikidataId", old.key, rank="deprecated")
    for c in item.best("P856"):
        if isinstance(c.value, str):
            facts.add("website", c.value, c.reference_url)
    for c in item.best("P571"):
        if c.time:
            facts.add("incorporationDate", c.time, c.reference_url)
    return facts.facts


@dataclass
class Write:
    ref: RecordRef
    data: dict[str, Any]
    managed: set[str]
    origin: str
    existing: int | None = None

    def send(self, client: CadreClient, author: int, resource: str) -> int:
        response, _ = write_record(
            client,
            author,
            resource,
            self.ref,
            self.data,
            self.managed,
            self.origin,
            folded=resource == "tenures" and self.existing is not None,
        )
        self.existing = int(response.json()["id"])
        return self.existing


def prepare_body(client: CadreClient, job: Publisher, body: Body) -> Write:
    item = body.item
    ref = wd_ref(item.qid)
    facts = body_facts(item, job.source)
    if not facts.get("name"):
        raise Conflict("missing body name")
    others = aliases(item)
    data: dict[str, Any] = {"facts": facts, "same_as": others}
    stored = {b.id: b for r in [ref, *others] if (b := lookup(client.get_body, r))}
    if len(stored) > 1:
        raise Conflict("redirect would merge bodies")
    old = next(iter(stored.values()), None)
    if old:
        if (
            old.status.value != "active"
            or old.territory_id != job.areas[body.area].id
            or old.body_type_code not in (None, job.body_type)
        ):
            raise Conflict("conflicting body status, territory or alignment")
    else:
        data["territory"] = RecordRef(namespace=job.territory_namespace, key=body.area)
        data["label"] = label(item)
    if not old or not old.body_type_code:
        data["body_type_code"] = job.body_type
    return Write(ref, data, BODY_FACTS, job.source, old.id if old else None)


def role_origins(position: PositionDetail, source: str) -> dict[str, RecordRef]:
    return {
        f.origin: RecordRef(namespace=f.namespace, key=f.key)
        for f in position.facts.get("name", [])
        if f.origin
        and f.origin.startswith(source + ":")
        and f.rank.value != "deprecated"
    }


def prepare_position(
    client: CadreClient,
    job: Publisher,
    body: Body,
    body_id: int | None,
    office: Office,
    positions: list[PositionDetail],
) -> Write:
    role = office.role
    origin = f"{job.source}:{role.key}"
    refs = [job.term_ref(t) for t in sorted(office.terms, key=lambda t: t.key)]
    item = office.item
    if item:
        refs = [wd_ref(item.qid), *aliases(item), *refs]
    # Keep the record that carries the generated name across holder turnover.
    anchors = [
        role_origins(p, job.source)[origin]
        for p in positions
        if origin in role_origins(p, job.source)
    ]
    for anchor in anchors:
        if anchor not in refs:
            refs.append(anchor)
    # On a replay the fetched positions already identify most statement
    # records. Only unknown records need individual lookups for collisions.
    known = {(r.namespace, r.key): p for p in positions for r in p.records}
    stored = {}
    for ref in refs:
        found = known.get((ref.namespace, ref.key)) or lookup(client.get_position, ref)
        if found:
            stored[found.id] = found
    if len(stored) > 1:
        raise Conflict("statement records belong to different positions")
    old = next(iter(stored.values()), None)
    data: dict[str, Any] = {}
    if old:
        if (
            old.body_id not in (None, body_id)
            or old.territory_id != job.areas[body.area].id
            or old.status.value != "active"
            or role_origins(old, job.source).keys() - {origin}
        ):
            raise Conflict("conflicting position body, territory, status or role")
        if item and any(
            r.namespace == "wikidata" and r.key not in {item.qid, item.requested}
            for r in old.records
        ):
            raise Conflict("conflicting dedicated office QID")
        if old.position_type_code and old.position_type_code != role.alignment:
            body.issue(
                role.key, "preserved existing alignment " + old.position_type_code
            )
    if not old or old.body_id is None:
        data["body"] = wd_ref(body.item.qid)
    if role.alignment and (not old or not old.position_type_code):
        data["position_type_code"] = role.alignment
    elif not role.alignment:
        body.issue(role.key, "review position alignment")

    title = f"{role.title}, {label(body.item)}"
    if item:
        ref = wd_ref(item.qid)
        facts = position_facts(item, aliases(item))
        if not facts.get("name") and not facts.get("alias"):
            raise Conflict("missing dedicated office name")
        origin = ORIGIN
        managed = POSITION_FACTS
    else:
        ref = anchors[0] if anchors else refs[0]
        generated = FactBuilder(model["Position"], body.item, origin)
        generated.add("name", title, lang="eng")
        facts = generated.facts
        managed = {"name"}
    # Only replace a picked label when the existing text came from this job.
    if not old or any(
        f.origin == f"{job.source}:{role.key}" and f.value == old.label
        for f in old.facts.get("name", [])
    ):
        data["label"] = (label(item) if item else title) or None
    data.update(facts=facts, same_as=[r for r in refs if r != ref])
    return Write(ref, data, managed, origin, old.id if old else None)


def prepare_person(client: CadreClient, wd: WikidataClient, holder: Item) -> Write:
    ref = wd_ref(holder.qid)
    others = aliases(holder)
    ids = {p.id for r in [ref, *others] if (p := lookup(client.get_person, r))}
    if len(ids) > 1:
        raise Conflict("redirect would merge people")
    facts = person_facts(wd, holder)
    if not facts:
        raise Conflict("missing named human")
    return Write(
        ref, {"facts": facts, "same_as": others}, MANAGED, ORIGIN, next(iter(ids), None)
    )


def prepare_term(
    client: CadreClient,
    job: Publisher,
    term: Term,
    person: Write,
    position: Write,
    linked: dict[str, Item],
) -> Write:
    ref = job.term_ref(term)
    old = lookup(client.get_tenure, ref)
    if old and not same_ends(old, person.existing, position.existing):
        raise Conflict(f"would reassign tenure {old.id}")
    origin = ORIGIN if term.person_side else job.source
    facts = tenure_facts(term.source, term.claim, linked, origin)
    data = {"person": person.ref, "position": position.ref, "facts": facts}
    return Write(ref, data, TENURE_FACTS, origin, old.id if old else None)


def review_dates(body: Body, office: Office) -> None:
    by_person: dict[str, list[Term]] = defaultdict(list)
    for t in office.terms:
        by_person[t.holder.qid].append(t)
    for q, terms in by_person.items():
        if len(terms) > 1 and any(
            not any(len(d) >= 7 for p in ("P580", "P582") for d in t.claim.dates(p))
            for t in terms
        ):
            body.issue(q, "possible duplicate terms for " + office.role.key)
        for a, b in combinations(terms, 2):
            # Two sources may agree on one boundary but give different days
            # or months for the other. Cadre decides what folds.
            for prop, other in (("P580", "P582"), ("P582", "P580")):
                common = {d[:7] for d in a.claim.dates(prop) if len(d) >= 7}
                if not any(d[:7] in common for d in b.claim.dates(prop)):
                    continue
                if any(
                    not (x.startswith(y) or y.startswith(x))
                    for x in a.claim.dates(other)
                    for y in b.claim.dates(other)
                ):
                    body.issue(
                        f"{a.key} {b.key}",
                        "inconsistent term dates for " + office.role.key,
                    )
                    break


@dataclass
class Publication:
    body: Write
    positions: dict[str, Write]
    people: dict[str, Write]
    tenures: list[Write]

    def publish(self, client: CadreClient, author: int) -> None:
        self.body.send(client, author, "bodies")
        for position in self.positions.values():
            position.send(client, author, "positions")
        for person in self.people.values():
            person.send(client, author, "persons")
        for tenure in self.tenures:
            tenure.send(client, author, "tenures")


def prepare(
    client: CadreClient,
    wd: WikidataClient,
    job: Publisher,
    body: Body,
    linked: dict[str, Item],
) -> Publication:
    record = prepare_body(client, job, body)
    plan = Publication(record, {}, {}, [])
    known = (
        [client.get_position(p.id) for p in client.all_positions(body=record.existing)]
        if record.existing
        else []
    )
    holders = [t.holder for o in body.offices.values() for t in o.terms]
    for namespace, items, props in [
        (job.seat_namespace, [body.item], set(body.roles.seats)),
        (TENURE_NAMESPACE, holders, {"P39"}),
    ]:
        keys = {r.key for p in known for r in p.records if r.namespace == namespace}
        if namespace == TENURE_NAMESPACE:
            # A vanished P39 may be the only way we ever discovered its holder.
            missing = {key.partition("-")[0] for key in keys} - {i.qid for i in items}
            items = [*items, *wd.fetch_items(sorted(missing)).values()]
        for key in sorted(vanished(keys, items, props)):
            body.issue(key, "statement missing or deprecated, left intact")

    for role, office in body.offices.items():
        review_dates(body, office)
        try:
            position = prepare_position(
                client, job, body, record.existing, office, known
            )
        except Conflict as exc:
            body.issue(role.key, str(exc))
            continue
        plan.positions[role.key] = position
        for term in office.terms:
            q = term.holder.qid
            try:
                person = plan.people.get(q) or prepare_person(client, wd, term.holder)
                tenure = prepare_term(client, job, term, person, position, linked)
            except (Conflict, MissingLink) as exc:
                body.issue(term.key, str(exc))
                continue
            plan.people[q] = person
            plan.tenures.append(tenure)
    return plan
