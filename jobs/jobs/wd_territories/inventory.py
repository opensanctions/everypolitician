"""Reconstruct governed units and their primary parents from current source data."""

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from itertools import batched

from cadet import Territory
from pepkit.cadre.records import by_qid
from pepkit.wikidata import Item, SparqlClient, WikidataClient, languages
from rigour.territories import get_territories

from jobs.wd_territories.spec import Membership, Spec

FORMER = "Q19953632"


@dataclass
class Unit:
    """Keep enough evidence to inspect a country without retaining every entity."""

    qid: str
    label: str
    classes: set[str]
    countries: set[str]
    parents: set[str]
    children: set[str]
    population: int | None
    observed: str | None
    ended: str | None
    status: str = "active"
    kind: str = ""
    parent: str = ""
    issue: str = ""
    alternatives: set[str] = field(default_factory=set)
    codes: dict[str, set[str]] = field(default_factory=dict)
    evidence: str = ""
    revision: int = 0
    existing: Territory | None = None
    # Published under a wider or a dissolved parent: the run moves it to its new one.
    refine: bool = False
    level: str = ""
    # Published at another level than its kind has now.
    relevel: bool = False
    # Classes the unit has no longer, with the last day of each.
    left: dict[str, str] = field(default_factory=dict)
    # What the item says of the past too, for a unit that has ended.
    last_parents: set[str] = field(default_factory=set)
    all_countries: set[str] = field(default_factory=set)

    @property
    def rigour(self) -> bool:
        """Tell whether rigour holds the territory, which then decides all but its population."""
        old = self.existing
        return old is not None and (
            bool(old.code) or any(r.namespace == "rigour" for r in old.records)
        )

    @property
    def ready(self) -> bool:
        """Tell whether a run can publish the unit, in use or dissolved."""
        return not self.issue and self.status in ("active", "dissolved")

    def dissolve(self, ended: str | None) -> None:
        """Mark the unit as ended, and place it where it last was."""
        self.status, self.ended = "dissolved", ended
        self.countries = self.all_countries
        self.parents = self.parents or self.last_parents

    @classmethod
    def read(cls, item: Item, today: date, properties: Iterable[str] = ()) -> "Unit":
        # JSONB can reorder languages. Keep the report fallback stable across caches.
        labels = dict(sorted(languages(item.labels)))
        label = (
            labels.get("eng") or labels.get("mul") or next(iter(labels.values()), "")
        )
        population, observed = item.population()
        ends = item.best("P576")
        dates = [d for c in ends if (d := c.time)]
        ended = max(dates, default=None)
        starts = [c.time for c in item.best("P571")]
        status = "active"
        if FORMER in item.current_qids("P31", today) or (ends and not ended):
            status = "former"
        elif starts and all(d and d > today.isoformat()[: len(d)] for d in starts):
            status = "future"
        classes = item.current_qids("P31", today)
        left = {
            c.qid: max(c.dates("P582"))
            for c in item.claims("P31")
            if c.qid
            and c.qid not in classes
            and c.rank != "deprecated"
            and any(c.dates("P582"))
        }
        unit = cls(
            item.qid,
            label,
            classes,
            item.current_qids("P17", today),
            item.current_qids("P131", today),
            item.current_qids("P150", today),
            population,
            observed,
            ended,
            status,
            revision=item.revision,
            codes={
                prop: {
                    text
                    for c in item.best(prop)
                    if c.current(today) and (text := c.text) is not None
                }
                for prop in properties
                if item.claims(prop)
            },
            left=left,
            last_parents=last_qids(item, "P131"),
            all_countries={q for c in item.claims("P17") if (q := c.qid)},
        )
        if ended and ended < today.isoformat()[: len(ended)]:
            unit.dissolve(ended)
        return unit


def last_qids(item: Item, prop: str) -> set[str]:
    """Return the links of a unit that no longer exists which ended last."""
    ends: dict[str, set[str]] = defaultdict(set)
    for claim in item.claims(prop):
        if claim.rank != "deprecated" and claim.qid:
            ends[max(claim.dates("P582"), default="9999")].add(claim.qid)
    return ends[max(ends)] if ends else set()


def discover(
    spec: Spec, wd: WikidataClient, service: SparqlClient, today: date
) -> dict[str, Unit]:
    """Check each candidate against the item itself, then follow administrative links."""
    graph: dict[str, Unit] = {}
    seen: set[str] = set()
    redirects: dict[str, str] = {}
    properties: set[str] = set()
    if roster := spec.membership:
        properties = {roster.identifier, *roster.parents.values()}
    properties.update(
        k.required_identifier for k in spec.kinds.values() if k.required_identifier
    )

    def fetch(keys: Iterable[str]) -> None:
        for batch in batched(sorted(set(keys) - seen - {spec.root}), 50):
            for requested, item in wd.fetch_items(batch).items():
                graph[item.qid] = Unit.read(item, today, properties)
                if item.qid != requested:
                    redirects[requested] = item.qid
            seen.update(batch)

    # Discovery hints only seed the pool. Recheck direct classes after reading
    # because the query service can lag behind Wikidata.
    classes = {qid: key for key, kind in spec.kinds.items() for qid in kind.classes}
    hints: dict[str, set[str]] = defaultdict(set)
    for cls, key in classes.items():
        for qid in service.instances(cls, spec.root, wd.max_age):
            hints[qid].add(key)
    anchors = {
        t.qid: key
        for key, kind in spec.kinds.items()
        if kind.rigour
        for t in get_territories()
        if t.parent
        and t.parent.code == spec.country
        and t.level == kind.level
        and t.qid
        and not t.is_historical
    }
    for qid, anchor in anchors.items():
        hints[qid].add(anchor)
    for qid, rule in spec.overrides.items():
        hints[qid].add(rule.kind)
    fetch(hints)
    # P150 can identify governed settlements which carry no specific class.
    children: dict[str, set[str]] = defaultdict(set)
    for key in spec.order():
        source = spec.kinds[key].children_of
        if not source:
            continue
        parents = [
            u
            for u in graph.values()
            if (
                source in {classes.get(c) for c in u.classes}
                or anchors.get(u.qid) == source
                or (u.qid in spec.overrides and spec.overrides[u.qid].kind == source)
                or source in children.get(u.qid, set())
            )
        ]
        listed = {u.qid: u.children for u in parents}
        if source == "country":
            root = wd.fetch_item(spec.root)
            if root is None:
                raise ValueError(f"Missing country item {spec.root}")
            listed[spec.root] = root.current_qids("P150", today)
        fetch(child for group in listed.values() for child in group)
        for parent, group in listed.items():
            for child in group:
                qid = redirects.get(child, child)
                hints[qid].add(key)
                if qid in graph and parent in graph[qid].parents:
                    children[qid].add(key)

    for old, new in redirects.items():
        if old in hints:
            hints[new].update(hints.pop(old))
    for qid, kinds in hints.items():
        if qid not in graph:
            graph[qid] = Unit(
                qid,
                "",
                set(),
                set(),
                set(),
                set(),
                None,
                None,
                None,
                issue="missing item",
            )
        unit = graph[qid]
        matches = {classes[c] for c in unit.classes if c in classes} | children.get(
            qid, set()
        )
        # Some items only say on the class that the municipality has ended.
        ends = {c: day for c, day in unit.left.items() if c in classes}
        ongoing = unit.status in ("active", "former") and qid not in spec.overrides
        if ongoing and ends and not matches and qid not in anchors:
            matches = {classes[c] for c in ends}
            unit.dissolve(max(ends.values()))
        if unit.status == "active" and unit.classes.intersection(spec.former_classes):
            unit.status = "former"
        if qid in anchors:
            matches.add(anchors[qid])
        override = spec.overrides.get(qid)
        if override:
            matches = {override.kind}
            if override.status:
                unit.status = override.status
            elif unit.status == "former":
                unit.status = "active"
        unit.kind = ", ".join(sorted(matches or kinds))
        if unit.issue:
            continue
        if alias := spec.aliases.get(qid):
            unit.issue = f"alias of {alias.of}"
        elif qid in spec.exclude:
            unit.issue = "excluded: " + spec.exclude[qid]
        elif unit.status != "active":
            unit.issue = unit.status
        elif unit.countries.isdisjoint({spec.root, spec.sovereign}) and not (
            override and override.parent
        ):
            unit.issue = "country mismatch"
        elif not matches:
            unit.issue = "unconfirmed kind"
        elif len(matches) > 1:
            unit.issue = "ambiguous kind"
        elif not unit.label:
            unit.issue = "missing label"

    # P131 often points to an administrative district with no government.
    # Preserve its links to reach the next eligible parent.
    frontier = set(graph)
    while frontier:
        above = {
            p
            for q in frontier
            for p in graph[q].parents
            if p not in graph and p != spec.root and p not in seen
        }
        fetch(above)
        frontier = {redirects.get(q, q) for q in above} & graph.keys()
    for unit in graph.values():
        unit.parents = {redirects.get(q, q) for q in unit.parents}
    return graph


class MembershipIndex:
    """Find a common parent without mistaking a body's seat for its whole area."""

    def __init__(self, rule: Membership, units: Iterable[Unit]):
        self.rule = rule
        self.groups = rule.read()
        self.bodies: dict[str, set[str]] = defaultdict(set)
        self.parents: dict[tuple[str, str], set[str]] = defaultdict(set)
        for u in units:
            if u.issue or u.status != "active":
                continue
            if u.kind in rule.kinds:
                for code in u.codes.get(rule.identifier, set()):
                    self.bodies[code].add(u.qid)
            if prop := rule.parents.get(u.kind):
                for code in u.codes.get(prop, set()):
                    self.parents[u.kind, code].add(u.qid)
                for code, qid in rule.aliases.get(u.kind, {}).items():
                    if u.qid == qid:
                        self.parents[u.kind, code].add(qid)

    def check(self, unit: Unit, choices: dict[str, set[str]]) -> None:
        """Use the narrowest shared government consistent with current parent claims."""
        codes = unit.codes.get(self.rule.identifier, set())
        if len(codes) != 1:
            unit.issue = "missing or ambiguous identifier"
            return
        code = next(iter(codes))
        unit.evidence = f"{self.rule.file} {code}"
        if self.bodies[code] != {unit.qid}:
            unit.issue = "duplicate identifier"
            return
        group = self.groups.get(code)
        if not group:
            unit.issue = "absent from membership list"
            return
        for kind, areas in group.items():
            hits = [self.parents[kind, c] for c in areas]
            matched = set.union(*hits)
            if choices[kind] - matched:
                unit.issue = "membership conflict"
                return
            if any(len(ids) > 1 for ids in hits):
                unit.issue = "ambiguous membership code"
                return
            # Several administrative codes can represent one government.
            if all(hits) and len(matched) == 1:
                choices[kind] = matched
            else:
                unit.alternatives.update(matched)
                choices[kind].clear()
        if not any(choices[k] for k in group):
            unit.issue = "no common parent"


def refines(
    unit: Unit, graph: dict[str, Unit], existing: dict[str, Territory], root: str
) -> bool:
    """Tell whether a published unit's new parent lies inside its current one.

    That is a tier inserted between them, the one parent change a run makes. A
    rigour territory keeps rigour's parent.
    """
    old = unit.existing
    if old is None or unit.rigour:
        return False
    qid, seen = unit.parent, {unit.qid}
    while qid and qid not in seen:
        seen.add(qid)
        current = existing.get(qid)
        if current is not None and current.id == old.parent_id:
            return True
        node = graph.get(qid)
        if qid == root or node is None or node.issue:
            return False
        qid = node.parent
    return False


def orphaned(unit: Unit, graph: dict[str, Unit], known: dict[int, Territory]) -> bool:
    """Tell whether the published parent of a unit has been dissolved."""
    old = unit.existing
    if old is None or unit.rigour or old.parent_id is None:
        return False
    parent = known[old.parent_id]
    return parent.status.value == "dissolved" or any(
        q in graph and graph[q].status == "dissolved" for q in by_qid([parent])
    )


def resolve(
    spec: Spec, graph: dict[str, Unit], known: Iterable[Territory]
) -> list[Unit]:
    """Resolve one primary tree, withholding children of unresolved jurisdictions."""
    territories = {t.id: t for t in known}
    existing = by_qid(territories.values())
    root = spec.root
    if root not in existing:
        raise ValueError(f"Load territory_base for {spec.country} before inspection")
    if existing[root].status.value != "active":
        raise ValueError(f"Inactive country root {root}")
    if spec.wikidata_country and existing[root].code != spec.country:
        raise ValueError(f"Cadre record for {root} does not match {spec.country}")

    def in_use(u: Unit) -> bool:
        return not u.issue and u.status == "active"

    def walk(
        qid: str, path: set[str], choices: dict[str, set[str]], past: bool = False
    ) -> None:
        """Collect the governments above, for a unit in use or one of the `past`.

        The item of an ended unit often names what it merged into, which may have
        ended too. Its parent is above those.
        """
        if alias := spec.aliases.get(qid):
            qid = alias.of
        if qid in path:
            raise ValueError("cycle")
        if qid == root:
            choices["country"].add(root)
            return
        node = graph.get(qid)
        if node is None:
            return
        override = spec.overrides.get(qid)
        if override and override.successor:
            walk(override.successor, path | {qid}, choices, past)
            return
        kind = spec.kinds.get(node.kind)
        if node.kind and qid not in spec.exclude and not (kind and kind.leaf):
            if node.kind in choices and (in_use(node) or not past):
                choices[node.kind].add(qid)
                return
            if not past:
                return
        elsewhere = node.countries and node.countries.isdisjoint({root, spec.sovereign})
        if elsewhere or (node.status != "active" and not past):
            return
        for p in node.parents:
            walk(p, path | {qid}, choices, past)

    candidates = [u for u in graph.values() if u.kind]
    matches = Counter(
        existing[u.qid].id for u in candidates if u.qid in existing and not u.issue
    )
    for u in candidates:
        current = existing.get(u.qid)
        u.existing = current
        if kind := spec.kinds.get(u.kind):
            u.level = current.level.value if current and u.rigour else kind.level
        if u.population is None and (known_size := spec.populations.get(u.qid)):
            u.population, u.observed = known_size.value, known_size.observed
        if current and current.status.value not in ("active", u.status):
            u.status = current.status.value
            u.issue = f"{u.status} in cadre"
        elif (
            current
            and not u.issue
            and (matches[current.id] > 1 or current.id == existing[root].id)
        ):
            u.issue = "shared cadre record"
    index = MembershipIndex(spec.membership, candidates) if spec.membership else None
    identified: dict[tuple[str, str], list[Unit]] = defaultdict(list)
    moved: list[Unit] = []
    for u in candidates:
        if u.issue:
            continue
        kind = spec.kinds[u.kind]
        override = spec.overrides.get(u.qid)
        if identifier := kind.required_identifier:
            codes = u.codes.get(identifier, set())
            # An override vouches for a unit too new to have a code.
            if len(codes) > 1 or not (codes or override):
                u.issue = f"missing or ambiguous {identifier}"
                continue
            if codes:
                identified[identifier, next(iter(codes))].append(u)
        choices: dict[str, set[str]] = {k: set() for k in kind.parents}
        choices.setdefault("country", set())
        parents = {override.parent} if override and override.parent else u.parents
        try:
            for parent in parents:
                walk(parent, {u.qid}, choices)
        except ValueError:
            u.issue = "cycle"
            continue
        if index and u.kind in index.rule.kinds and not (override and override.parent):
            index.check(u, choices)
            problem = str(u.issue)
            if problem == "no common parent" and "country" in kind.parents:
                u.issue = problem = ""
                choices["country"].add(root)
            if problem:
                continue
        # A dissolved government contains nothing any more.
        for found in choices.values():
            found -= {q for q in found if q in graph and graph[q].status == "dissolved"}
        eligible = [choices[k] for k in kind.parents if choices[k]]
        if not eligible:
            u.issue = "missing parent"
            continue
        u.alternatives.update(*eligible)
        if len(eligible[0]) != 1:
            u.issue = "ambiguous parent"
            continue
        u.parent = next(iter(eligible[0]))
        u.alternatives.remove(u.parent)
        old = existing.get(u.qid)
        if old:
            prior = existing.get(u.parent)
            u.relevel = old.level.value != u.level
            # rigour decides where its own territories lie.
            if not u.rigour and (not prior or old.parent_id != prior.id):
                moved.append(u)

    for u in moved:
        if refines(u, graph, existing, root) or orphaned(u, graph, territories):
            u.refine = True
        else:
            u.issue = "cadre parent conflict"
    for (prop, code), units in identified.items():
        if len(units) > 1:
            for unit in units:
                unit.issue = f"duplicate {prop} {code}"
    order = {k: i for i, k in enumerate(spec.order())}
    candidates.sort(key=lambda u: (order.get(u.kind, len(order)), u.qid))
    for u in candidates:
        if not u.issue and u.parent != root and graph[u.parent].issue:
            u.issue = "unresolved parent"

    def settle(u: Unit) -> None:
        """Place a dissolved unit in the narrowest unit in use, else in the country."""
        u.issue = ""
        kind = spec.kinds.get(u.kind)
        if kind is None:
            u.issue = "ambiguous kind"
        elif not u.label:
            u.issue = "missing label"
        elif u.countries.isdisjoint({root, spec.sovereign}):
            u.issue = "country mismatch"
        if kind is None or u.issue:
            return
        u.parent = root
        override = spec.overrides.get(u.qid)
        if override and override.parent:
            u.parent = override.parent
            return
        choices: dict[str, set[str]] = {k: set() for k in (*kind.parents, "country")}
        try:
            for parent in u.parents:
                walk(parent, {u.qid}, choices, past=True)
        except ValueError:
            return
        for name in kind.parents:
            if len(choices[name]) == 1:
                u.parent = next(iter(choices[name]))
                return

    for u in candidates:
        if u.status != "dissolved" or u.qid in spec.exclude or u.qid in spec.aliases:
            continue
        settle(u)
        if u.existing is None or u.issue:
            continue
        # The record may belong to a unit in use, which must not end with this one.
        if u.rigour or any(q != u.qid and q in graph for q in by_qid([u.existing])):
            u.issue = "shared cadre record"
            continue
        u.relevel = u.existing.level.value != u.level
        # One published while in use stays where it is.
        if u.existing.parent_id is not None:
            above = by_qid([territories[u.existing.parent_id]])
            u.parent = next(iter(above), u.parent)
    for qid, alias in spec.aliases.items():
        holder, target = existing.get(qid), graph.get(alias.of)
        if target is None:
            raise ValueError(f"Alias {qid} names {alias.of}, which is no unit")
        if holder and (not target.existing or holder.id != target.existing.id):
            target.issue = f"alias {qid} is cadre territory {holder.id}"
    candidates.sort(key=lambda u: u.status == "dissolved")
    return candidates


def outside_inventory(
    spec: Spec, rows: list[Unit], known: list[Territory]
) -> list[Territory]:
    """Flag finer units under this root that discovery may have lost since a prior run."""
    children: dict[int | None, list[Territory]] = defaultdict(list)
    roots: list[int] = []
    for t in known:
        children[t.parent_id].append(t)
        if spec.root in by_qid([t]):
            roots.append(t.id)
    seen = {u.qid for u in rows}
    absent: list[Territory] = []
    while roots:
        for t in children[roots.pop()]:
            roots.append(t.id)
            if t.code or t.status.value != "active":
                continue
            keys = by_qid([t]).keys()
            if keys and keys.isdisjoint(seen):
                absent.append(t)
    return absent
