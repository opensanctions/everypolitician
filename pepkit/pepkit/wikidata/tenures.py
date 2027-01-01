"""Collect appointment statements without deciding cadre tenure identity."""

from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from itertools import combinations

from pepkit.wikidata.client import WikidataClient
from pepkit.wikidata.lang import label
from pepkit.wikidata.model import Claim, Item, statement_key
from pepkit.wikidata.people import is_human
from pepkit.wikidata.positions import (
    Position,
    Role,
    Roles,
    dedicated,
)
from pepkit.wikidata.sparql import SparqlClient

TIES = ("P108", "P463", "P1416", "P102")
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

    def dates(self, prop: str) -> tuple[str, ...]:
        return tuple(self.claim.dates(prop))


@dataclass
class Body:
    item: Item
    area: str
    roles: Roles
    offices: dict[Role, Position] = field(default_factory=dict)
    issues: list[tuple[str, str]] = field(default_factory=list)
    ambiguous: set[Role] = field(default_factory=set)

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
    ) -> None:
        key = statement_key(claim)
        if marker := capacity(claim):
            self.issue(key or source.qid, f"review {marker} appointment")
        elif role is None:
            self.issue(claim.statement_id or "", "unknown or conflicting role")
        elif not key:
            self.issue(source.qid, "missing or invalid statement GUID")
        elif not holder or not is_human(holder):
            self.issue(key, "missing or non-human holder")
        elif role not in self.ambiguous:
            office = self.offices.setdefault(role, Position(role))
            if not any(t.key == key for t in office.terms):
                office.terms.append(
                    Appointment(source, claim, holder, key, prop, office)
                )


def _selectors(bodies: dict[str, Body]) -> set[str]:
    """Return the qualifiers that can name the body of a generic office."""
    return {p for b in bodies.values() for p in b.roles.qualifiers} | {"P642"}


def scoped_people(
    wd: WikidataClient, service: SparqlClient, bodies: dict[str, Body]
) -> set[str]:
    """Find people whose office or tie to an organisation names one of the bodies."""
    path = "|".join(f"pq:{p}" for p in sorted(_selectors(bodies)))
    ties = " UNION ".join(f"{{ ?person p:{p} ?s . ?s ps:{p} ?body }}" for p in TIES)
    rows = service.batches(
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
            body.add(roles.pop(), person, c, person, prop=prop)


def collect(
    wd: WikidataClient,
    service: SparqlClient,
    bodies: dict[str, Body],
) -> None:
    """Fill in the offices of the bodies, with the issues that need a person to look.

    Candidates are discovered in batches, and each claim is checked on its owner.
    """
    if not bodies:
        return
    offices = dedicated(wd, service, bodies)
    selectors = _selectors(bodies)
    people = scoped_people(wd, service, bodies)
    people |= holders_for(wd, service, set(offices))
    seats = [
        (b, p, b.item, c, b.roles.qualify(role, c))
        for b in bodies.values()
        for p, role in b.roles.seats.items()
        for c in b.item.claims(p)
        if c.rank != "deprecated"
    ]
    for b in bodies.values():
        for position in b.offices.values():
            if position.item:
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
    people.update(c.qid for _, _, _, c, _ in seats if c.qid)
    holders = wd.fetch_items(sorted(people))
    for body, prop, source, c, seat_role in seats:
        body.add(seat_role, source, c, holders.get(c.qid or ""), prop=prop)
    for holder in {i.qid: i for i in holders.values()}.values():
        ties_to(holder, bodies, offices)
        read_p39(holder, bodies, offices, selectors)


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
        body.add(refined, person, claim, person, prop="P39")


def read_holders(offices: Iterable[Item], holders: Iterable[Item]) -> list[Position]:
    """Read when people held offices, from the statements on either side.

    For many offices at once, whose bodies are not known: find the people with
    `holders_for` and the offices' P1308, and pass their items in batches of any size.
    Each office is returned, even if none of these people held it. Those who only
    stood in are among its terms, and `capacity` tells them apart.
    """
    positions: dict[str, Position] = {}
    known: dict[str, Position] = {}
    for office in offices:
        position = positions.setdefault(
            office.qid, Position(Role(office.qid, label(office)), office)
        )
        known[office.qid] = known[office.requested] = position
    people = {
        q: holder
        for holder in holders
        if is_human(holder)
        for q in (holder.requested, holder.qid)
    }
    seen: set[str] = set()

    def add(source: Item, claim: Claim, holder: Item, prop: str, pos: Position) -> None:
        key = statement_key(claim)
        if claim.rank == "deprecated" or not key or key in seen:
            return
        seen.add(key)
        pos.terms.append(Appointment(source, claim, holder, key, prop, pos))

    for holder in {h.qid: h for h in people.values()}.values():
        for claim in holder.claims("P39"):
            if held := known.get(claim.qid or ""):
                add(holder, claim, holder, "P39", held)
    for position in positions.values():
        assert position.item
        for claim in position.item.claims("P1308"):
            if person := people.get(claim.qid or ""):
                add(position.item, claim, person, "P1308", position)
    return list(positions.values())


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


def _bound(term: Appointment, prop: str) -> str:
    return min(term.dates(prop), default="")


def same_office(a: Position, b: Position) -> bool:
    """Tell whether two roles in a body are one office that goes by two names.

    One person has to start or end in both at the same time, to the month where it is
    known. Nobody may hold the one while someone else holds the other, which would make
    them two offices.
    """
    shared = False
    for x in a.terms:
        for y in b.terms:
            starts = _bound(x, "P580"), _bound(y, "P580")
            ends = _bound(x, "P582"), _bound(y, "P582")
            if x.holder.qid == y.holder.qid:
                shared |= any(
                    d and e and (d[:7].startswith(e[:7]) or e[:7].startswith(d[:7]))
                    for d, e in (starts, ends)
                )
            elif all(starts) and not any(
                end and end[: len(start)] <= start[: len(end)]
                for end, start in ((ends[0], starts[1]), (ends[1], starts[0]))
            ):
                return False
    return shared


def comparisons(position: Position) -> Iterator[tuple[Appointment, Appointment, str]]:
    grouped: dict[str, list[Appointment]] = defaultdict(list)
    for t in position.terms:
        grouped[t.holder.qid].append(t)
    for group in grouped.values():
        for a, b in combinations(group, 2):
            yield a, b, compare(a, b)
