"""Office identity, role vocabularies and links to organisations."""

from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass, field
from functools import cache
from typing import TYPE_CHECKING, Any

import yaml

from pepkit.refdata import refdata_path
from pepkit.wikidata.client import WikidataClient
from pepkit.wikidata.model import Claim, Item
from pepkit.wikidata.sparql import SparqlClient

if TYPE_CHECKING:
    from pepkit.wikidata.tenures import Appointment, Body


@cache
def generic_positions() -> set[str]:
    """Recognise titles like 'mayor' that cannot identify an office on their own."""
    # Includes peploop/generic_positions.csv at 1a6cec5 and generic SOE roles.
    # Check only the target itself. A specific office may subclass a generic one.
    with refdata_path("generic_positions.csv").open(encoding="utf-8") as f:
        return {row["qid"] for row in csv.DictReader(f)}


@dataclass(frozen=True)
class Role:
    key: str
    title: str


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
        qualifiers = claim.qualifiers("P2868")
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


SECTIONS = ("roles", "seats", "generic", "refinements", "offices", "co_targets")


@dataclass(frozen=True)
class BodyRoles:
    """The vocabulary of one reviewed organisation and the scope it is filed under."""

    scope: str
    roles: Roles


@dataclass(frozen=True)
class Vocabulary:
    """The reviewed roles of a body type and the position types they align to.

    `roles` applies to any body of the type; `bodies` holds organisations whose
    heads and offices were reviewed one by one.
    """

    alignments: dict[str, str]
    roles: Roles
    bodies: dict[str, BodyRoles]
    # Roles whose type only holds in a body without any of the roles named here.
    unless: dict[str, set[str]] = field(default_factory=dict)
    # Roles that can be another name for the role they point to.
    folds: dict[str, str] = field(default_factory=dict)


def _roles(spec: dict[str, Any]) -> Roles:
    titles: dict[str, str] = spec.get("roles", {})

    def role(key: str) -> Role:
        if key not in titles:
            raise ValueError(f"Role {key!r} has no title")
        return Role(key, titles[key])

    qualifiers = spec.get("qualifiers")
    return Roles(
        {p: role(k) for p, k in spec.get("seats", {}).items()},
        {q: role(k) for q, k in spec.get("generic", {}).items()},
        {
            role(k): {q: role(r) for q, r in narrower.items()}
            for k, narrower in spec.get("refinements", {}).items()
        },
        {q: role(k) for q, k in spec.get("offices", {}).items()},
        {q: set(targets) for q, targets in spec.get("co_targets", {}).items()},
        **({"qualifiers": tuple(qualifiers)} if qualifiers else {}),
    )


def _check(spec: dict[str, Any], allowed: set[str], where: str) -> None:
    if unknown := spec.keys() - allowed:
        raise ValueError(f"Unknown keys in {where}: {sorted(unknown)}")


@cache
def vocabulary(kind: str) -> Vocabulary:
    """Load the reviewed roles of a body type, such as `party`, from the reference data.

    A body's own sections extend the shared ones, entry by entry.
    """
    where = f"roles/{kind}.yml"
    with refdata_path("roles", f"{kind}.yml").open(encoding="utf-8") as f:
        data: dict[str, Any] = yaml.safe_load(f)
    _check(
        data,
        {*SECTIONS, "qualifiers", "alignments", "unless", "folds", "bodies"},
        where,
    )
    base = {
        k: v
        for k, v in data.items()
        if k not in ("alignments", "unless", "folds", "bodies")
    }
    bodies = {}
    for qid, spec in data.get("bodies", {}).items():
        _check(spec, {*SECTIONS, "qualifiers", "scope"}, f"{where} {qid}")
        merged = base | {s: base.get(s, {}) | spec[s] for s in SECTIONS if s in spec}
        if "qualifiers" in spec:
            merged["qualifiers"] = spec["qualifiers"]
        bodies[qid] = BodyRoles(spec["scope"], _roles(merged))
    unless = {role: set(others) for role, others in data.get("unless", {}).items()}
    folds: dict[str, str] = data.get("folds", {})
    return Vocabulary(data.get("alignments", {}), _roles(base), bodies, unless, folds)


@dataclass(frozen=True)
class GivenName:
    """An English name that a model gave a position its source has no name for."""

    value: str
    # The model and prompt behind it, and its grounds, for the audit log.
    by: str
    reason: str


@dataclass
class Position:
    role: Role
    item: Item | None = None
    # For a position without an item to take a name from.
    name: GivenName | None = None
    terms: list[Appointment] = field(default_factory=list)


SCOPE = ("P2389", "P361", "P1001", "P642")


def links(item: Item, props: tuple[str, ...]) -> set[str]:
    return {
        q
        for p in props
        for c in item.claims(p)
        if c.rank != "deprecated" and (q := c.qid)
    }


def _office_links(
    wd: WikidataClient, service: SparqlClient, items: dict[str, Item]
) -> dict[str, set[str]]:
    """Broad candidates, including offices scoped by a weak association only."""
    found = {q: links(i, ("P2388",)) for q, i in items.items()}
    for row in service.batches(
        items,
        lambda values: (
            f"""SELECT DISTINCT ?body ?office WHERE {{
      VALUES ?body {{ {values} }}
      {{ ?office p:P2389/ps:P2389 ?body }} UNION {{
        ?office (p:P361/ps:P361|p:P1001/ps:P1001|p:P642/ps:P642) ?body .
        {{ ?office p:P1308 ?holder }} UNION {{ ?statement ps:P39 ?office }}
      }}
    }}"""
        ),
        wd.max_age,
    ):
        found[row["body"].qid].add(row["office"].qid)
    return found


def dedicated(
    wd: WikidataClient, service: SparqlClient, bodies: dict[str, Body]
) -> dict[str, tuple[Body, Role]]:
    candidates = _office_links(wd, service, {q: b.item for q, b in bodies.items()})
    inverse: dict[str, set[str]] = defaultdict(set)
    for q, body in bodies.items():
        for c in body.item.claims("P2388"):
            if c.rank != "deprecated" and c.qid:
                inverse[c.qid].add(q)
    keys = {q for group in candidates.values() for q in group}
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
        weak = links(item, SCOPE[1:])
        # An envoy can belong to an organisation and serve in a different
        # jurisdiction. Require a reviewed office and a single parent.
        parents = links(item, ("P361",))
        if not targets and len(parents) == 1:
            parent = next(iter(parents))
            if parent in bodies and key in bodies[parent].roles.offices:
                targets = parents
        if (
            not targets
            and len(weak) == 1
            and (
                item.claims("P1308") or links(item, ("P31",)) & {"Q4164871", "Q294414"}
            )
        ):
            targets = weak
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
            if (
                item.qid in generic_positions()
                or item.qid in vocabulary.generic
                or (not explicit and len(matches) != 1)
            ):
                body.issue(key, "unresolved office role or body")
                continue
            role = explicit or next(iter(matches))
            office = body.offices.setdefault(role, Position(role))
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
