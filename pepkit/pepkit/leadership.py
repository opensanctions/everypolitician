"""Read leadership statements on organisations, offices and people."""

from collections import defaultdict
from dataclasses import dataclass, field

from pepkit.sparql import SparqlClient
from pepkit.wikidata import Claim, Item, WikidataClient, languages, statement_key


@dataclass(frozen=True)
class Role:
    key: str
    title: str
    alignment: str | None


def label(item: Item) -> str:
    names = dict(languages(item.labels))
    return names.get("eng") or names.get("mul") or min(names.values(), default="")


@dataclass(frozen=True)
class Roles:
    """The calling job supplies the vocabulary for one organisation."""

    seats: dict[str, Role]
    generic: dict[str, Role]
    refinements: dict[Role, dict[str, Role]] = field(default_factory=dict)
    # A reviewed office may direct both a parent and one of its organs.
    offices: dict[str, Role] = field(default_factory=dict)
    co_targets: dict[str, set[str]] = field(default_factory=dict)
    qualifiers: tuple[str, ...] = ("P108", "P2389")

    def qualify(self, role: Role, claim: Claim) -> Role | None:
        qualifiers = claim.data.get("qualifiers", {}).get("P2868", [])
        if not qualifiers:
            return role
        qids = list(claim.qualifier_qids("P2868"))
        refinements = self.refinements.get(role, {})
        roles = {
            role if self.generic.get(q) == role else refinements.get(q) for q in qids
        }
        if len(qids) == len(qualifiers) and len(roles) == 1:
            return roles.pop()
        return None


@dataclass
class Term:
    source: Item
    claim: Claim
    holder: Item
    key: str
    person_side: bool


@dataclass
class Office:
    role: Role
    item: Item | None = None
    terms: list[Term] = field(default_factory=list)


@dataclass
class Body:
    item: Item
    area: str
    roles: Roles
    offices: dict[Role, Office] = field(default_factory=dict)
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
        person_side: bool,
    ) -> None:
        key = statement_key(claim)
        if role is None:
            self.issue(claim.statement_id or "", "unknown or conflicting role")
        elif not key:
            self.issue(source.qid, "missing or invalid statement GUID")
        elif not holder or not any(
            c.qid == "Q5" and c.rank != "deprecated" for c in holder.claims("P31")
        ):
            self.issue(key, "missing or non-human holder")
        elif role not in self.ambiguous:
            office = self.offices.setdefault(role, Office(role))
            office.terms.append(Term(source, claim, holder, key, person_side))


def dedicated(
    wd: WikidataClient, service: SparqlClient, bodies: dict[str, Body]
) -> dict[str, tuple[Body, Role]]:
    rows = service.batches(
        bodies,
        lambda values: (
            f"""SELECT DISTINCT ?office WHERE {{
        VALUES ?body {{ {values} }} ?office p:P2389/ps:P2389 ?body .
    }}"""
        ),
        wd.max_age,
    )
    inverse: dict[str, set[str]] = defaultdict(set)
    for q, body in bodies.items():
        for c in body.item.claims("P2388"):
            if c.rank != "deprecated" and c.qid:
                inverse[c.qid].add(q)
    keys = {row["office"].qid for row in rows} | inverse.keys()
    for body in bodies.values():
        keys.update(body.roles.offices)
    items = wd.fetch_items(sorted(keys))
    result: dict[str, tuple[Body, Role]] = {}
    for key in sorted(keys):
        if key not in items:
            for q in inverse[key] | {
                q for q, b in bodies.items() if key in b.roles.offices
            }:
                bodies[q].issue(key, "missing office")
                if key in bodies[q].roles.offices:
                    bodies[q].ambiguous.add(bodies[q].roles.offices[key])
            continue
        item = items[key]
        forward = {
            c.qid for c in item.claims("P2389") if c.rank != "deprecated" and c.qid
        }
        targets = forward | inverse[key]
        for q, body in bodies.items():
            vocabulary = body.roles
            explicit = vocabulary.offices.get(key)
            if q not in targets:
                if explicit:
                    body.ambiguous.add(explicit)
                    body.issue(key, "office no longer linked to body")
                continue
            others = targets - {q} - vocabulary.co_targets.get(key, set())
            if (forward and q not in forward) or others:
                if explicit:
                    body.ambiguous.add(explicit)
                body.issue(key, "conflicting office targets")
                continue
            matches = {
                vocabulary.generic[c.qid]
                for prop in ("P279", "P31")
                for c in item.claims(prop)
                if c.rank != "deprecated" and c.qid in vocabulary.generic
            }
            if explicit and (item.qid != key or matches - {explicit}):
                body.ambiguous.add(explicit)
                body.issue(key, "redirected or conflicting reviewed office")
                continue
            if item.qid in vocabulary.generic or (not explicit and len(matches) != 1):
                body.issue(key, "unresolved office role or body")
                continue
            role = explicit or next(iter(matches))
            office = body.offices.setdefault(role, Office(role))
            if office.item and office.item.qid != item.qid:
                body.ambiguous.add(role)
                body.issue(role.key, "multiple dedicated offices for role")
            else:
                office.item = item
                result[key] = result[item.qid] = (body, role)
    for body in bodies.values():
        for role in body.ambiguous:
            body.offices.pop(role, None)
    return {q: (b, r) for q, (b, r) in result.items() if r not in b.ambiguous}


def collect(wd: WikidataClient, service: SparqlClient, bodies: dict[str, Body]) -> None:
    """Use reverse queries for discovery only. Re-read each statement on its owner."""
    offices = dedicated(wd, service, bodies)
    selectors = {p for b in bodies.values() for p in b.roles.qualifiers}
    path = "|".join(f"pq:{p}" for p in sorted(selectors))
    rows = service.batches(
        bodies,
        lambda values: (
            f"""SELECT DISTINCT ?person WHERE {{
        VALUES ?body {{ {values} }} ?person p:P39 ?s . ?s {path} ?body .
    }}"""
        ),
        wd.max_age,
    )
    rows += service.batches(
        offices,
        lambda values: (
            f"""SELECT DISTINCT ?person WHERE {{
        VALUES ?office {{ {values} }} ?person p:P39/ps:P39 ?office .
    }}"""
        ),
        wd.max_age,
    )
    people = {row["person"].qid for row in rows}
    seats = [
        (body, prop, c)
        for body in bodies.values()
        for prop in body.roles.seats
        for c in body.item.claims(prop)
        if c.rank != "deprecated"
    ]
    people.update(c.qid for _, _, c in seats if c.qid)
    holders = wd.fetch_items(sorted(people))
    for body, prop, c in seats:
        body.add(
            body.roles.qualify(body.roles.seats[prop], c),
            body.item,
            c,
            holders.get(c.qid or ""),
            person_side=False,
        )
    # A person may have arrived through several queries or redirects.
    for person in {i.qid: i for i in holders.values()}.values():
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
                    for p in body.roles.qualifiers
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
            body.add(refined, person, claim, person, person_side=True)
