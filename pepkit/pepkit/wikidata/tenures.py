"""Collect appointment statements without deciding cadre tenure identity."""

from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from itertools import combinations

from pepkit.wikidata.client import WikidataClient
from pepkit.wikidata.lang import label
from pepkit.wikidata.model import Claim, Item, statement_key
from pepkit.wikidata.positions import (
    SCOPE,
    Position,
    Role,
    Roles,
    dedicated,
    generic_positions,
    links,
)
from pepkit.wikidata.sparql import SparqlClient, Value

TIES = ("P108", "P463", "P1416", "P102")
SEATS = ("P169", "P488", "P1037", "P3320", "P5052", "P3975")
ROLE_QUALIFIERS = ("P39", "P2868")


CAPACITIES = {
    "Q4895105": "interim",
    "Q3153784": "acting",
    "Q4676846": "acting",
    # The performing art, which editors pick by mistake.
    "Q222749": "acting",
}


def capacity(claim: Claim) -> str:
    """Tell whether someone only stood in, as "acting" or "interim", else nothing."""
    for p in ("P2868", "P3831", "P39", "P1480", "P5102"):
        for q in claim.qualifier_qids(p):
            if q in CAPACITIES:
                return CAPACITIES[q]
    return ""


@dataclass
class Appointment:
    source: Item
    claim: Claim
    holder: Item
    key: str
    prop: str
    position: Position = field(repr=False, compare=False)
    paths: set[str] = field(default_factory=set)

    @property
    def capacity(self) -> str:
        if self.position.role.key.startswith("deputy"):
            return "deputy"
        return capacity(self.claim)

    def dates(self, prop: str) -> tuple[str, ...]:
        return tuple(self.claim.dates(prop))

    @property
    def reference(self) -> str:
        return self.claim.reference_url or self.source.revision_url


@dataclass
class Body:
    item: Item
    area: str
    roles: Roles
    offices: dict[Role, Position] = field(default_factory=dict)
    issues: list[tuple[str, str]] = field(default_factory=list)
    ambiguous: set[Role] = field(default_factory=set)

    leads: list[tuple[str, str]] = field(default_factory=list)

    def issue(self, evidence: str, reason: str) -> None:
        self.issues.append((evidence, reason))

    def add(
        self,
        role: Role | None,
        source: Item,
        claim: Claim,
        holder: Item | None,
        *,
        prop: str,
        path: str = "",
    ) -> None:
        key = statement_key(claim)
        if marker := capacity(claim):
            self.issue(key or source.qid, f"review {marker} appointment")
        elif role is None:
            self.issue(claim.statement_id or "", "unknown or conflicting role")
        elif not key:
            self.issue(source.qid, "missing or invalid statement GUID")
        elif not holder or not any(
            c.qid == "Q5" and c.rank != "deprecated" for c in holder.claims("P31")
        ):
            self.issue(key, "missing or non-human holder")
        elif role not in self.ambiguous:
            office = self.offices.setdefault(role, Position(role))
            existing = next((t for t in office.terms if t.key == key), None)
            if existing:
                existing.paths.add(path or prop)
            else:
                office.terms.append(
                    Appointment(
                        source, claim, holder, key, prop, office, {path or prop}
                    )
                )


@dataclass
class Research:
    bodies: dict[str, Body]
    standalone: dict[str, Position] = field(default_factory=dict)
    leads: list[tuple[str, str]] = field(default_factory=list)
    skipped: list[tuple[Claim, str]] = field(default_factory=list)
    items: dict[str, Item] = field(default_factory=dict)

    def positions(self) -> Iterator[Position]:
        yield from self.standalone.values()
        for body in self.bodies.values():
            yield from body.offices.values()

    def appointments(self) -> Iterator[Appointment]:
        for position in self.positions():
            yield from position.terms


def related_people(
    wd: WikidataClient, service: SparqlClient, bodies: set[str], selectors: set[str]
) -> list[dict[str, Value]]:
    path = "|".join(f"pq:{p}" for p in sorted(selectors))
    ties = " UNION ".join(f"{{ ?person p:{p} ?s . ?s ps:{p} ?body }}" for p in TIES)
    return service.batches(
        bodies,
        lambda values: (
            f"""SELECT DISTINCT ?person ?body WHERE {{
        VALUES ?body {{ {values} }}
        {{ ?person p:P39 ?s . ?s {path} ?body }} UNION {{
            {{ {ties} }} ?s (pq:P39|pq:P2868) ?role .
        }}
    }}"""
        ),
        wd.max_age,
    )


def scoped_people(
    wd: WikidataClient, service: SparqlClient, bodies: dict[str, Body]
) -> set[str]:
    selectors = {p for b in bodies.values() for p in b.roles.qualifiers} | {"P642"}
    rows = related_people(wd, service, set(bodies), selectors)
    return {row["person"].qid for row in rows}


def holders_for(
    wd: WikidataClient, service: SparqlClient, offices: set[str]
) -> set[str]:
    rows = service.batches(
        offices,
        lambda values: (
            f"""SELECT DISTINCT ?person WHERE {{
        VALUES ?office {{ {values} }} ?person p:P39/ps:P39 ?office .
    }}"""
        ),
        wd.max_age,
    )
    return {row["person"].qid for row in rows}


def ties_to(
    person: Item, bodies: dict[str, Body], offices: dict[str, tuple[Body, Role]]
) -> None:
    for prop in TIES:
        for c in person.claims(prop):
            if c.rank == "deprecated" or not c.qid or c.qid not in bodies:
                continue
            body = bodies[c.qid]
            values = [q for p in ROLE_QUALIFIERS for q in c.qualifier_qids(p)]
            evidence = statement_key(c) or person.qid
            if not values:
                body.leads.append((evidence, "unqualified " + prop))
                continue
            roles: set[Role | None] = set()
            for q in values:
                if q in offices and offices[q][0] is body:
                    roles.add(offices[q][1])
                else:
                    roles.add(body.roles.generic.get(q))
            if (
                len(roles) != 1
                or None in roles
                or len(values) != sum(len(c.qualifiers(p)) for p in ROLE_QUALIFIERS)
                or (prop == "P102" and prop not in body.roles.qualifiers)
            ):
                body.issue(evidence, "ambiguous or unknown role on " + prop)
                continue
            body.add(
                roles.pop(),
                person,
                c,
                person,
                prop=prop,
                path=prop
                + "."
                + "+".join(p for p in ROLE_QUALIFIERS if c.qualified(p)),
            )


def collect(
    wd: WikidataClient,
    service: SparqlClient,
    bodies: dict[str, Body],
    *,
    person: Item | None = None,
    resolved: dict[str, tuple[Body, Role]] | None = None,
) -> Research:
    """Discover candidates in batches and check each claim on its owner."""
    result = Research(bodies)
    if not bodies:
        return result
    offices = dedicated(wd, service, bodies) if resolved is None else resolved
    selectors = {p for b in bodies.values() for p in b.roles.qualifiers} | {"P642"}
    people = (
        set()
        if person
        else scoped_people(wd, service, bodies) | holders_for(wd, service, set(offices))
    )
    seats = [
        (b, p, b.item, c, b.roles.qualify(role, c))
        for b in bodies.values()
        for p, role in b.roles.seats.items()
        if resolved is None
        or any(
            role == r or r in b.roles.refinements.get(role, {}).values()
            for _, r in resolved.values()
        )
        for c in b.item.claims(p)
        if c.rank != "deprecated"
    ]
    for b in bodies.values():
        for position in b.offices.values():
            if position.item:
                if resolved is not None and position.item.qid not in resolved:
                    continue
                for c in position.item.claims("P1308"):
                    if c.rank != "deprecated":
                        refined = b.roles.qualify(position.role, c)
                        seats.append(
                            (
                                b,
                                "P1308",
                                position.item,
                                c,
                                refined if refined == position.role else None,
                            )
                        )
    if person:
        holders = {person.requested: person, person.qid: person}
    else:
        people.update(c.qid for _, _, _, c, _ in seats if c.qid)
        holders = wd.fetch_items(sorted(people))
    result.items.update(holders)
    for body, prop, source, c, seat_role in seats:
        if person and c.qid not in holders:
            if c.qid:
                body.leads.append((c.qid, "other holder via " + prop))
            continue
        body.add(seat_role, source, c, holders.get(c.qid or ""), prop=prop)
    for holder in {i.qid: i for i in holders.values()}.values():
        ties_to(holder, bodies, offices)
        read_p39(holder, bodies, offices, selectors)
    return result


def read_p39(
    person: Item,
    bodies: dict[str, Body],
    offices: dict[str, tuple[Body, Role]],
    selectors: set[str],
) -> None:
    for claim in person.claims("P39"):
        if claim.rank == "deprecated" or not claim.qid:
            continue
        targets = {q for p in selectors for q in claim.qualifier_qids(p)}
        dedicated_role = claim.qid in offices
        if dedicated_role:
            body, role = offices[claim.qid]
            targets -= body.roles.co_targets.get(claim.qid, set())
            targets.add(body.item.qid)
        elif targets & bodies.keys():
            body = bodies[min(targets & bodies.keys())]
            if not any(
                body.item.qid in claim.qualifier_qids(p)
                for p in (*body.roles.qualifiers, "P642")
            ):
                continue
            if claim.qid not in body.roles.generic:
                body.issue(
                    claim.statement_id or person.qid,
                    "unmapped P39 role " + claim.qid,
                )
                continue
            role = body.roles.generic[claim.qid]
        else:
            continue
        if len(targets) != 1:
            body.issue(claim.statement_id or person.qid, "ambiguous P39 body")
            continue
        refined = body.roles.qualify(role, claim)
        if dedicated_role and refined != role:
            body.issue(
                claim.statement_id or person.qid,
                "conflicting dedicated office role",
            )
            continue
        body.add(
            refined,
            person,
            claim,
            person,
            prop="P39",
            path="P39.office" if dedicated_role else "P39.scoped",
        )


def from_organisation(
    wd: WikidataClient, service: SparqlClient, body: Body
) -> Research:
    return collect(wd, service, {body.item.qid: body})


Resolver = Callable[[Item], Body | None]


def person_offices(
    wd: WikidataClient, person: Item, qualifiers: tuple[str, ...] = ()
) -> Research:
    """Load P39 targets and linked qualifiers once, including redirect aliases."""
    result = Research({})
    claims = {}
    targets = set()
    for c in person.claims("P39"):
        if c.rank == "deprecated":
            continue
        key = statement_key(c)
        if not key:
            result.skipped.append((c, "invalid or missing statement ID"))
        elif not c.qid:
            result.skipped.append((c, "no position QID"))
        elif marker := capacity(c):
            result.skipped.append((c, f"review {marker} appointment"))
        elif c.qid in generic_positions():
            result.skipped.append((c, "generic position"))
        else:
            claims[key] = c
            targets.add(c.qid)
            targets.update(q for p in qualifiers for q in c.qualifier_qids(p))
    result.items = wd.fetch_items(sorted(targets))
    for key, c in claims.items():
        item = result.items.get(c.qid or "")
        if not item:
            result.skipped.append((c, "missing position item"))
        elif item.qid in generic_positions():
            result.skipped.append((c, f"redirect to generic position {item.qid}"))
        else:
            pos = result.standalone.setdefault(
                item.qid, Position(Role(item.qid, label(item)), item)
            )
            pos.terms.append(
                Appointment(person, c, person, key, "P39", pos, {"P39.office"})
            )
    return result


def reverse_subject(
    wd: WikidataClient, service: SparqlClient, person: Item
) -> tuple[set[str], set[str]]:
    branches = " UNION ".join(f"{{ ?source p:{p}/ps:{p} ?person }}" for p in SEATS)
    rows = service.batches(
        {person.requested, person.qid},
        lambda values: (
            f"""SELECT DISTINCT ?source ?office WHERE {{
       VALUES ?person {{ {values} }}
       {{ {branches} }} UNION {{ ?office p:P1308/ps:P1308 ?person }}
    }}"""
        ),
        wd.max_age,
    )
    return (
        {r["source"].qid for r in rows if "source" in r},
        {r["office"].qid for r in rows if "office" in r},
    )


def from_person(
    wd: WikidataClient,
    service: SparqlClient,
    person: Item,
    resolve: Resolver,
    qualifiers: tuple[str, ...] = (),
) -> Research:
    """Expand only the requested person's appointments. Queue other holders."""
    result = person_offices(wd, person, qualifiers)
    orgs, offices = reverse_subject(wd, service, person)
    orgs.update(links(person, TIES))
    orgs.update(
        q
        for c in person.claims("P39")
        if c.rank != "deprecated"
        for p in ("P108", "P2389", "P642", "P102")
        for q in c.qualifier_qids(p)
    )
    offices.update(result.standalone)
    items = wd.fetch_items(sorted(offices))
    for item in {v.qid: v for v in items.values()}.values():
        orgs.update(links(item, SCOPE))
        if item.qid in generic_positions():
            continue
        for c in item.claims("P1308"):
            if c.rank == "deprecated":
                continue
            if c.qid not in {person.requested, person.qid}:
                if c.qid:
                    result.leads.append((c.qid, "other holder of " + item.qid))
                continue
            if marker := capacity(c):
                result.skipped.append((c, f"review {marker} appointment"))
                continue
            if key := statement_key(c):
                pos = result.standalone.setdefault(
                    item.qid, Position(Role(item.qid, label(item)), item)
                )
                pos.terms.append(
                    Appointment(item, c, person, key, "P1308", pos, {"P1308"})
                )
    for row in service.batches(
        offices,
        lambda v: (
            f"SELECT DISTINCT ?body WHERE {{ VALUES ?office {{ {v} }} ?body p:P2388/ps:P2388 ?office }}"
        ),
        wd.max_age,
    ):
        orgs.add(row["body"].qid)
    for q, item in wd.fetch_items(sorted(orgs)).items():
        body = resolve(item)
        if body:
            result.bodies[item.qid] = body
        else:
            result.leads.append((q, "check body eligibility"))
            for prop in SEATS:
                for claim in item.claims(prop):
                    if claim.rank != "deprecated" and claim.qid in {
                        person.requested,
                        person.qid,
                    }:
                        result.leads.append(
                            (
                                statement_key(claim) or q,
                                f"{prop} on unclassified body {q}",
                            )
                        )
    scoped = collect(wd, service, result.bodies, person=person)
    for b in scoped.bodies.values():
        b.offices = {r: o for r, o in b.offices.items() if o.terms}
        for pos in b.offices.values():
            if pos.item:
                result.standalone.pop(pos.item.qid, None)
    accepted = {t.key for t in scoped.appointments()}
    for key, pos in list(result.standalone.items()):
        pos.terms = [t for t in pos.terms if t.key not in accepted]
        if not pos.terms:
            del result.standalone[key]
    result.skipped = [
        (c, reason) for c, reason in result.skipped if statement_key(c) not in accepted
    ]
    return result


def read_holders(offices: Iterable[Item], holders: Iterable[Item]) -> Research:
    """Read when people held offices, from the statements on either side.

    For many offices at once, whose bodies are not known: find the people with
    `holders_for` and the offices' P1308, and pass their items in batches of any size.
    Each office is in `standalone`, even if none of these people held it. Those who only
    stood in are among its terms, and `capacity` tells them apart.
    """
    result = Research({})
    known: dict[str, Position] = {}
    for office in offices:
        position = result.standalone.setdefault(
            office.qid, Position(Role(office.qid, label(office)), office)
        )
        known[office.qid] = known[office.requested] = position
    people = {
        q: holder
        for holder in holders
        if "Q5" in links(holder, ("P31",))
        for q in (holder.requested, holder.qid)
    }
    seen: set[str] = set()

    def add(source: Item, claim: Claim, holder: Item, prop: str, pos: Position) -> None:
        key = statement_key(claim)
        if claim.rank == "deprecated" or not key or key in seen:
            return
        seen.add(key)
        pos.terms.append(Appointment(source, claim, holder, key, prop, pos, {prop}))

    for holder in {h.qid: h for h in people.values()}.values():
        for claim in holder.claims("P39"):
            if held := known.get(claim.qid or ""):
                add(holder, claim, holder, "P39", held)
    for position in result.standalone.values():
        assert position.item
        for claim in position.item.claims("P1308"):
            if person := people.get(claim.qid or ""):
                add(position.item, claim, person, "P1308", position)
    return result


def from_position(
    wd: WikidataClient, service: SparqlClient, item: Item, resolve: Resolver
) -> Research:
    """Check all holders of one dedicated office, including inverse links."""
    result = Research({})
    if item.qid in generic_positions() or item.requested in generic_positions():
        result.leads.append((item.qid, "generic position"))
        return result
    targets = links(item, SCOPE)
    for row in service.batches(
        {item.qid, item.requested},
        lambda v: (
            f"SELECT DISTINCT ?body WHERE {{ VALUES ?office {{ {v} }} ?body p:P2388/ps:P2388 ?office }}"
        ),
        wd.max_age,
    ):
        targets.add(row["body"].qid)
    resolved = {}
    for org in wd.fetch_items(sorted(targets)).values():
        body = resolve(org)
        if not body:
            continue
        mapping = dedicated(wd, service, {org.qid: body})
        if item.qid in mapping:
            result.bodies[org.qid] = body
            resolved = {
                q: match
                for q, match in mapping.items()
                if match[1] == mapping[item.qid][1]
            }
        else:
            result.leads.append((org.qid, "unconfirmed office scope"))
    if len(result.bodies) == 1:
        collect(wd, service, result.bodies, resolved=resolved)
        for b in result.bodies.values():
            b.offices = {
                r: o for r, o in b.offices.items() if o.item and o.item.qid == item.qid
            }
        return result
    if result.bodies:
        result.leads.append((item.qid, "competing bodies"))
        result.bodies.clear()
    people = holders_for(wd, service, {item.qid, item.requested}) | links(
        item, ("P1308",)
    )
    found = read_holders([item], wd.fetch_items(sorted(people)).values())
    for office in found.standalone.values():
        for term in office.terms:
            if marker := capacity(term.claim):
                result.skipped.append((term.claim, f"review {marker} appointment"))
        office.terms = [t for t in office.terms if not capacity(t.claim)]
    result.standalone.update(found.standalone)
    return result


def compare(a: Appointment, b: Appointment) -> str:
    """Describe source evidence. Only the server knows whether it folds."""
    starts = [t.dates("P580") for t in (a, b)]
    ends = [t.dates("P582") for t in (a, b)]
    for left, right in ((0, 1), (1, 0)):
        if ends[left] and starts[right]:
            end, start = max(ends[left]), min(starts[right])
            if end[: len(start)] < start[: len(end)]:
                return "separate service"
    if not all(starts[i] or ends[i] for i in (0, 1)):
        return "undated evidence"
    conflict = False
    agreement = False
    for x, y in (starts, ends):
        for d in x:
            for e in y:
                if not (d.startswith(e) or e.startswith(d)):
                    conflict = True
                elif min(len(d), len(e)) >= 7:
                    agreement = True
    if conflict:
        if all(starts + ends) and any(
            max(starts[i])[: len(min(starts[j]))]
            < min(starts[j])[: len(max(starts[i]))]
            and min(ends[i])[: len(max(ends[j]))] > max(ends[j])[: len(min(ends[i]))]
            for i, j in ((0, 1), (1, 0))
        ):
            return "overlapping service"
        return "inconsistent term dates"
    if any(
        x and y and not any(min(len(d), len(e)) >= 7 for d in x for e in y)
        for x, y in (starts, ends)
    ):
        return "imprecise evidence"
    return "corroborating evidence" if agreement else "incomplete boundaries"


def comparisons(position: Position) -> Iterator[tuple[Appointment, Appointment, str]]:
    grouped: dict[str, list[Appointment]] = defaultdict(list)
    for t in position.terms:
        grouped[t.holder.qid].append(t)
    for group in grouped.values():
        for a, b in combinations(group, 2):
            yield a, b, compare(a, b)
