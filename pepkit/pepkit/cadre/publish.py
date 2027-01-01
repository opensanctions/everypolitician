"""Resolve a complete body against cadre before writing any part of it."""

from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from typing import Any

from cadet import (
    CadreClient,
    PositionDetail,
    RecordRef,
    TenureDetail,
    Territory,
)
from followthemoney import model

from pepkit.cadre.facts import ORIGIN, FactBuilder, Facts, write_record
from pepkit.cadre.person import LINKS, MANAGED, person_facts
from pepkit.cadre.records import aliases, lookup, wd_ref
from pepkit.cadre.terms import (
    LINKED,
    POSITION_FACTS,
    TENURE_FACTS,
    TENURE_NAMESPACE,
    position_facts,
    same_ends,
    tenure_facts,
    vanished,
)
from pepkit.wikidata import Item, MissingLink, WikidataClient, label
from pepkit.wikidata.diplomacy import Accreditation, Diplomacy
from pepkit.wikidata.positions import Position
from pepkit.wikidata.tenures import TIES, Appointment, Body, comparisons, same_office


@dataclass(frozen=True)
class Publisher:
    """How one job publishes its bodies: its source, body type and namespaces."""

    source: str
    body_type: str
    seat_namespace: str
    areas: dict[str, Territory]
    territory_namespace: str = "wikidata"

    alignments: dict[str, str] = field(default_factory=dict)
    # Roles that lose their type in a body that also has one of the roles named here.
    unless: dict[str, set[str]] = field(default_factory=dict)
    # Roles that can be another name for the role they point to.
    folds: dict[str, str] = field(default_factory=dict)
    # Whether it brings in the bodies too, or only what is inside those cadre holds.
    brings_bodies: bool = True

    def alignment(self, role: str, body: Body) -> str | None:
        """Return the position type of a role, if the body leaves no doubt about it."""
        if self.unless.get(role, set()) & {r.key for r in body.offices}:
            return None
        return self.alignments.get(role)

    def term_ref(self, term: Appointment) -> RecordRef:
        ns = namespace(term.prop, self.seat_namespace)
        return RecordRef(namespace=ns, key=term.key)


def namespace(prop: str, seat_namespace: str) -> str:
    """Return the record namespace for a statement found on `prop`."""
    if prop == "P39":
        return TENURE_NAMESPACE
    if prop == "P1308":
        return "wikidata-p1308"
    if prop in TIES:
        return "wikidata-org-role"
    return seat_namespace


BODY_FACTS = {
    "wikidataId",
    "name",
    "alias",
    # Never sent, so that a refresh retires any that is stored: the text is in `notes`.
    "description",
    "notes",
    "website",
    "incorporationDate",
}


class Conflict(Exception):
    """The evidence cannot be applied without a human decision."""


def body_facts(item: Item, source: str) -> Facts:
    """Describe an organisation from its Wikidata item."""
    facts = FactBuilder(model["Organization"], item, source)
    facts.labels("name", item.labels)
    facts.labels("alias", item.aliases)
    facts.labels("notes", item.descriptions)
    facts.add("wikidataId", item.qid)
    for old in aliases(item):
        facts.add("wikidataId", old.key, rank="deprecated")
    for c in item.best("P856"):
        if c.text is not None:
            facts.add("website", c.text, c.reference_url)
    for c in item.best("P571"):
        if c.time:
            facts.add("incorporationDate", c.time, c.reference_url)
    return facts.facts


@dataclass
class Write:
    """One record to write to cadre, with the facts this job owns on it."""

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


def _prepare_body(client: CadreClient, job: Publisher, body: Body) -> Write:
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
    if not job.brings_bodies and (not old or old.body_type_code != job.body_type):
        raise Conflict("cadre doesn't have the body under this type")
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


def _role_origins(position: PositionDetail, source: str) -> dict[str, RecordRef]:
    return {
        f.origin: RecordRef(namespace=f.namespace, key=f.key)
        for f in position.facts.get("name", [])
        if f.origin
        and f.origin.startswith(source + ":")
        and f.rank.value != "deprecated"
    }


def _prepare_position(
    client: CadreClient,
    job: Publisher,
    body: Body,
    body_id: int | None,
    office: Position,
    positions: list[PositionDetail],
) -> Write:
    role = office.role
    alignment = job.alignment(role.key, body)
    origin = f"{job.source}:{role.key}"
    # A position merged in cadre keeps the name it got under the other role.
    names = {role.key, *(k for k, other in job.folds.items() if other == role.key)}
    origins = {f"{job.source}:{name}" for name in names}
    refs = [job.term_ref(t) for t in sorted(office.terms, key=lambda t: t.key)]
    item = office.item
    if not item and not office.name:
        raise Conflict("position has no name")
    if item:
        refs = [wd_ref(item.qid), *aliases(item), *refs]
    # Keep the record that carries the generated name across holder turnover.
    anchors = [
        _role_origins(p, job.source)[origin]
        for p in positions
        if origin in _role_origins(p, job.source)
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
            or _role_origins(old, job.source).keys() - origins
        ):
            raise Conflict("conflicting position body, territory, status or role")
        if item and any(
            r.namespace == "wikidata" and r.key not in {item.qid, item.requested}
            for r in old.records
        ):
            raise Conflict("conflicting dedicated office QID")
        if old.position_type_code and old.position_type_code != alignment:
            body.issue(
                role.key, "preserved existing alignment " + old.position_type_code
            )
    if not old or old.body_id is None:
        data["body"] = wd_ref(body.item.qid)
    if alignment and (not old or not old.position_type_code):
        data["position_type_code"] = alignment
    elif not alignment:
        body.issue(role.key, "review position alignment")

    if item:
        ref = wd_ref(item.qid)
        facts = position_facts(item, aliases(item))
        if not facts.get("name") and not facts.get("alias"):
            raise Conflict("missing dedicated office name")
        origin = ORIGIN
        managed = POSITION_FACTS
    else:
        assert office.name
        ref = anchors[0] if anchors else refs[0]
        generated = FactBuilder(model["Position"], body.item, origin)
        generated.add("name", office.name.value, lang="eng")
        facts = generated.facts
        managed = {"name"}
        data["audit"] = {"note": f"{office.name.by}\n{office.name.reason}"}
    # Only replace a picked label when the existing text came from this job.
    if not old or any(
        f.origin == f"{job.source}:{role.key}" and f.value == old.label
        for f in old.facts.get("name", [])
    ):
        title = office.name.value if office.name else ""
        data["label"] = (label(item) if item else title) or None
    data.update(facts=facts, same_as=[r for r in refs if r != ref])
    return Write(ref, data, managed, origin, old.id if old else None)


def _fold_offices(job: Publisher, body: Body, positions: list[PositionDetail]) -> None:
    """Join roles of a body that are one office, unless cadre has them as two."""
    offices = {role.key: role for role in body.offices}
    held = {(r.namespace, r.key): p.id for p in positions for r in p.records}

    def stored(office: Position) -> set[int]:
        refs = [job.term_ref(t) for t in office.terms]
        if office.item:
            refs += [wd_ref(office.item.qid), *aliases(office.item)]
        return {held[r.namespace, r.key] for r in refs if (r.namespace, r.key) in held}

    for name, target in job.folds.items():
        if name not in offices or target not in offices:
            continue
        office, other = body.offices[offices[name]], body.offices[offices[target]]
        if office.item or not same_office(office, other):
            continue
        ids = stored(office) | stored(other)
        if len(ids) > 1:
            listed = " and ".join(map(str, sorted(ids)))
            body.issue(name, f"may be one position in cadre: {listed}")
            continue
        del body.offices[offices[name]]
        known = {t.key for t in other.terms}
        other.terms += [
            replace(t, position=other) for t in office.terms if t.key not in known
        ]


def prepare_person(client: CadreClient, wd: WikidataClient, holder: Item) -> Write:
    """Plan a holder's biography, refusing one who is no named human or is two people."""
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


def prepare_tenure(
    client: CadreClient,
    ref: RecordRef,
    term: Appointment,
    person: Write,
    position: Write,
    linked: dict[str, Item],
    origin: str = ORIGIN,
) -> tuple[Write, TenureDetail | None]:
    """Plan the tenure for one appointment, with the one cadre holds under its key.

    For any office, whether or not its body is known. A statement that has moved to
    another person or position is refused, never reassigned.
    """
    old = lookup(client.get_tenure, ref)
    if old and not same_ends(old, person.existing, position.existing):
        raise Conflict(f"would reassign tenure {old.id}")
    facts = tenure_facts(term.source, term.claim, linked, origin)
    data = {"person": person.ref, "position": position.ref, "facts": facts}
    return Write(ref, data, TENURE_FACTS, origin, old.id if old else None), old


def prepare_term(
    client: CadreClient,
    job: Publisher,
    term: Appointment,
    person: Write,
    position: Write,
    linked: dict[str, Item],
    body: Body,
) -> Write:
    """Plan the tenure for one appointment, flagging dates that contradict other sources."""
    ref = job.term_ref(term)
    origin = job.source if ref.namespace == job.seat_namespace else ORIGIN
    write, old = prepare_tenure(client, ref, term, person, position, linked, origin)
    if old:
        # A later correction can contradict another source on a folded tenure.
        # Inspect the underlying facts before cadre picks the aggregate dates.
        for prop in ("startDate", "endDate", "periodStart", "periodEnd"):
            for stored in old.facts.get(prop, []):
                if stored.rank.value == "deprecated" or (
                    stored.namespace,
                    stored.key,
                ) == (ref.namespace, ref.key):
                    continue
                if any(
                    not (
                        f["value"].startswith(stored.value)
                        or stored.value.startswith(f["value"])
                    )
                    for f in write.data["facts"].get(prop, [])
                ):
                    body.issue(
                        f"{term.key} {stored.key}",
                        f"conflicting {prop} inside tenure {old.id}",
                    )
    return write


def linked_items(wd: WikidataClient, terms: Iterable[Appointment]) -> dict[str, Item]:
    """Fetch what terms and their holders' biographies link to, in one go.

    `prepare` and `prepare_tenure` need the items. The biographies find theirs in the
    cache, where each would otherwise send a request of its own.
    """
    terms = list(terms)
    keys = {q for t in terms for p in LINKED for q in t.claim.qualifier_qids(p)}
    keys.update(q for t in terms for p in LINKS for q in t.holder.qids(p))
    return wd.fetch_items(sorted(keys))


def review_dates(body: Body, office: Position) -> None:
    """Flag terms of an office that may duplicate or contradict each other."""
    for a, b, reason in comparisons(office):
        if reason in {
            "undated evidence",
            "imprecise evidence",
            "incomplete boundaries",
        }:
            body.issue(a.holder.qid, "possible duplicate terms for " + office.role.key)
        elif reason in {"inconsistent term dates", "overlapping service"}:
            body.issue(f"{a.key} {b.key}", reason + " for " + office.role.key)


@dataclass
class Publication:
    """Everything one body publishes, written in dependency order."""

    body: Write
    positions: dict[str, Write]
    people: dict[str, Write]
    tenures: list[Write]
    brings_body: bool = True

    def publish(self, client: CadreClient, author: int) -> None:
        if self.brings_body:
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
    """Plan a body with its positions, people and tenures without writing anything."""
    record = _prepare_body(client, job, body)
    plan = Publication(record, {}, {}, [], job.brings_bodies)
    known = (
        [client.get_position(p.id) for p in client.all_positions(body=record.existing)]
        if record.existing
        else []
    )
    holders = [t.holder for o in body.offices.values() for t in o.terms]
    sources: list[tuple[str, list[Item], set[str]]] = [
        (job.seat_namespace, [body.item], set(body.roles.seats)),
        (TENURE_NAMESPACE, holders, {"P39"}),
        ("wikidata-org-role", holders, set(TIES)),
        (
            "wikidata-p1308",
            [o.item for o in body.offices.values() if o.item],
            {"P1308"},
        ),
    ]
    for namespace, items, props in sources:
        keys = {r.key for p in known for r in p.records if r.namespace == namespace}
        if namespace != job.seat_namespace:
            # A vanished P39 may be the only way we ever discovered its holder.
            missing = {key.partition("-")[0] for key in keys} - {i.qid for i in items}
            items = [*items, *wd.fetch_items(sorted(missing)).values()]
        for key in sorted(vanished(keys, items, props)):
            body.issue(key, "statement missing or deprecated, left intact")

    _fold_offices(job, body, known)
    for role, office in body.offices.items():
        review_dates(body, office)
        try:
            position = _prepare_position(
                client, job, body, record.existing, office, known
            )
        except Conflict as exc:
            body.issue(role.key, str(exc))
            continue
        accepted = []
        for term in office.terms:
            q = term.holder.qid
            try:
                person = plan.people.get(q) or prepare_person(client, wd, term.holder)
                tenure = prepare_term(client, job, term, person, position, linked, body)
            except (Conflict, MissingLink) as exc:
                body.issue(term.key, str(exc))
                continue
            accepted.append((term, person, tenure))
        # Never attach a rejected statement as an alias of a new position.
        if len(accepted) != len(office.terms):
            if not accepted:
                continue
            subset = replace(office, terms=[t for t, _, _ in accepted])
            try:
                position = _prepare_position(
                    client, job, body, record.existing, subset, known
                )
            except Conflict as exc:
                body.issue(role.key, str(exc))
                continue
        plan.positions[role.key] = position
        for term, person, tenure in accepted:
            tenure.data["position"] = position.ref
            plan.people[term.holder.qid] = person
            plan.tenures.append(tenure)
    return plan


class UnresolvedOffice(Exception):
    """A source ambiguity that affects only the terms of this office."""


def _territories(
    client: CadreClient, qids: Iterable[str], known: dict[str, int | None]
) -> tuple[dict[int, RecordRef], list[str]]:
    """Resolve QIDs to distinct cadre territories, and name those cadre lacks.

    `known` memoises territory ids by QID across the offices of a run.
    """
    refs: dict[int, RecordRef] = {}
    lacking = []
    for qid in qids:
        ref = client.ref("wikidata", qid)
        if qid not in known:
            place = lookup(client.get_territory, ref)
            known[qid] = place.id if place else None
        territory_id = known[qid]
        if territory_id is None:
            lacking.append(qid)
        else:
            refs.setdefault(territory_id, ref)
    return refs, lacking


def _office_territory(
    client: CadreClient, item: Item, known: dict[str, int | None]
) -> RecordRef:
    """Resolve an office's jurisdiction, else its country, to one cadre territory.

    Many mayors name their municipality only as what they direct.
    """
    if not item.best("P1001"):
        directed = [c.qid for c in item.best("P2389") if c.qid]
        refs, _ = _territories(client, directed, known)
        if len(refs) == 1:
            return next(iter(refs.values()))
    # A missing local jurisdiction must not turn a municipal office into a national one.
    prop = "P1001" if item.best("P1001") else "P17"
    qids = [claim.qid for claim in item.best(prop)]
    if None in qids:
        raise UnresolvedOffice(f"unknown {prop} value")
    refs, lacking = _territories(client, filter(None, qids), known)
    if lacking:
        raise UnresolvedOffice(f"unresolved {prop} territory {lacking[0]}")
    if not refs:
        raise UnresolvedOffice("missing jurisdiction and country")
    if len(refs) > 1:
        raise UnresolvedOffice(f"conflicting {prop} territories")
    return next(iter(refs.values()))


def accredited(
    client: CadreClient, sides: Accreditation, known: dict[str, int | None]
) -> dict[str, RecordRef]:
    """Return the territories to write for a diplomatic post or mission.

    The sending state is required and has to be certain. A receiver cadre lacks, an
    organisation or a former state, is left out, but a post accredited to several is
    refused: it is as many positions, and none of them is the one Wikidata describes.
    A place cadre lacks beside one it knows is a predecessor, as the Papal States are
    of the Holy See, and no contradiction.
    """
    senders, _ = _territories(client, sorted(sides.senders), known)
    if len(senders) != 1:
        problem = "conflicting" if senders else "unknown"
        raise UnresolvedOffice(f"{problem} sending state")
    found = {"territory": next(iter(senders.values()))}
    receivers, _ = _territories(client, sorted(sides.receivers), known)
    if len(receivers) > 1:
        raise UnresolvedOffice("accredited to several territories")
    if receivers and not senders.keys() & receivers.keys():
        found["receiving_territory"] = next(iter(receivers.values()))
    return found


def office_record(
    client: CadreClient,
    item: Item,
    requested: set[str],
    known: dict[str, int | None],
    diplomacy: Diplomacy,
) -> tuple[dict[str, Any], int | None]:
    """Build the write for a standalone office and find the position it updates.

    The territories are only set on create, so a refresh never moves a position. A
    diplomat's is the sending state, and one whose sender is not certain is refused.
    """
    ref = client.ref("wikidata", item.qid)
    others = [client.ref("wikidata", q) for q in sorted(requested - {item.qid})]
    ids = {p.id for r in [ref, *others] if (p := lookup(client.get_position, r))}
    if len(ids) > 1:
        raise UnresolvedOffice(
            f"redirect would merge different positions at {item.qid}"
        )
    facts = position_facts(item, others)
    body: dict[str, Any] = {"facts": facts, "same_as": others}
    if not ids:
        if not facts.get("name") and not facts.get("alias"):
            raise UnresolvedOffice("missing position name")
        sides = diplomacy.of_office(item)
        if sides:
            body |= accredited(client, sides, known)
        else:
            body["territory"] = _office_territory(client, item, known)
    return body, next(iter(ids), None)
