"""Publish resolved units without changing the boundaries of territories in use."""

import logging
from collections import Counter
from itertools import batched, groupby
from typing import Any

from cadet import CadreClient, Territory
from followthemoney import model
from pepkit import Cache
from pepkit.cadre.facts import FactBuilder
from pepkit.cadre.records import by_qid
from pepkit.parallel import parallel_map
from pepkit.wikidata import Item

from jobs.wd_territories.inventory import Unit
from jobs.wd_territories.spec import LEVELS, Spec

log = logging.getLogger(__name__)


def aliases(spec: Spec, unit: Unit) -> list[str]:
    """Return the further QIDs of a unit that its territory in cadre lacks."""
    held = by_qid([unit.existing]) if unit.existing else {}
    return [q for q, a in spec.aliases.items() if a.of == unit.qid and q not in held]


def amended(spec: Spec, unit: Unit) -> bool:
    """Tell whether a published unit differs from cadre in more than names, population and level."""
    old = unit.existing
    return old is not None and bool(
        unit.refine or aliases(spec, unit) or (not unit.rigour and redated(unit, old))
    )


def redated(unit: Unit, old: Territory) -> bool:
    """Tell whether cadre has another status or dissolution date for a unit.

    A date it already has stays where the item no longer gives one.
    """
    if old.status.value != unit.status:
        return True
    return bool(unit.ended and unit.status == "dissolved") and (
        old.dissolution_date != unit.ended
    )


def payload(
    client: CadreClient, spec: Spec, unit: Unit, item: Item, old: Territory | None
) -> dict[str, Any]:
    """Preserve what rigour decides, and give an existing unit only what has changed."""
    data: dict[str, Any] = {}
    note = f"wd_territories {spec.country} {unit.kind} {item.revision_url}"
    if unit.population is not None and (not old or old.population is None):
        data["population"] = unit.population
        given = spec.populations.get(unit.qid)
        if given and given.value == unit.population:
            note += f" population {given.source} ({given.observed})"
        else:
            note += f" P1082 ({unit.observed or 'undated'})"
    if more := aliases(spec, unit):
        data["same_as"] = [client.ref("wikidata", q) for q in more]
        note += "".join(f" {q}: {spec.aliases[q].note}" for q in more)
    if not unit.rigour:
        names = FactBuilder(model["Territory"], item, origin="wd_territories")
        names.labels("name", item.labels)
        names.labels("alias", item.aliases)
        if not names.facts.get("name"):
            raise ValueError(f"No usable name for {unit.qid}")
        names.add("wikidataId", unit.qid)
        data["facts"] = names.facts
    if old and unit.refine:
        data["parent"] = client.ref("wikidata", unit.parent)
        note += f" moved into {unit.parent}"
    if old and not unit.rigour and redated(unit, old):
        data["status"] = unit.status
        data["dissolution_date"] = unit.ended if unit.status == "dissolved" else None
        note += f" {unit.status} {unit.ended or ''}".rstrip()
    if not old:
        data.update(
            parent=client.ref("wikidata", unit.parent),
            level=unit.level,
            status=unit.status,
        )
        if unit.evidence and spec.membership:
            note += f" {unit.evidence} {spec.membership.source}"
        if override := spec.overrides.get(unit.qid):
            note += f" {override.note}"
        if unit.status == "dissolved":
            data["dissolution_date"] = unit.ended
            note += f" dissolved {unit.ended or ''}".rstrip()
    if data:
        data["audit"] = {"note": note}
    return data


def relevel(client: CadreClient, spec: Spec, units: list[Unit]) -> int:
    """Give units the level of their tier, in an order that keeps no child above its parent."""
    depth = {kind: i for i, kind in enumerate(spec.order())}

    def lowered(u: Unit) -> bool:
        assert u.existing is not None
        return LEVELS.index(u.level) > LEVELS.index(u.existing.level.value)

    down = [u for u in units if u.relevel and lowered(u)]
    up = [u for u in units if u.relevel and not lowered(u)]
    down.sort(key=lambda u: -depth[u.kind])
    up.sort(key=lambda u: depth[u.kind])
    for unit in [*down, *up]:
        note = f"wd_territories {spec.country} {unit.kind} is a {unit.level} tier"
        ref = client.ref("wikidata", unit.qid)
        client.write("territories", ref, {"level": unit.level, "audit": {"note": note}})
    return len(down) + len(up)


def publish(
    client: CadreClient,
    cache: Cache,
    spec: Spec,
    rows: list[Unit],
    *,
    resume: bool = False,
) -> Counter[str]:
    """Write a resolved inventory parent first, using the revisions just inspected."""
    ready = {spec.root}
    counts: Counter[str] = Counter()
    current = [u for u in rows if u.ready]
    if changed := relevel(client, spec, current):
        counts["relevelled"] = changed

    def write(job: tuple[Unit, dict[str, Any]]) -> str:
        unit, data = job
        ref = client.ref("wikidata", unit.qid)
        response = client.write("territories", ref, data)
        sent = {
            (prop, f["value"], f["lang"], f["source_url"])
            for prop, facts in data.get("facts", {}).items()
            for f in facts
        }
        stored = {
            (prop, f["value"], f["lang"], f["source_url"])
            for prop, facts in response.json()["facts"].items()
            for f in facts
            if f["origin"] == "wd_territories"
        }
        if sent - stored:
            raise RuntimeError(f"Missing facts in response for {unit.qid}")
        if response.status_code == 201:
            return "created"
        return "amended" if amended(spec, unit) else "updated"

    # Kinds are already in dependency order. A batch never includes its own parent.
    for kind, group in groupby(current, key=lambda u: u.kind):
        for batch in batched(group, 50):
            pending = []
            for u in batch:
                # A unit that stays where it is needs nothing of its parent.
                if u.parent not in ready and (u.existing is None or u.refine):
                    raise ValueError(f"Unverified parent {u.parent} for {u.qid}")
                if (
                    resume
                    and not amended(spec, u)
                    and u.existing
                    and (u.existing.population is not None or u.population is None)
                ):
                    counts["present"] += 1
                else:
                    pending.append(u)
            items = cache.get_items(u.qid for u in pending) if pending else {}
            jobs = []
            for u in pending:
                raw = items.get(u.qid)
                if not raw or raw["lastrevid"] != u.revision or raw["id"] != u.qid:
                    raise ValueError(f"Reinspect changed or missing item {u.qid}")
                data = payload(client, spec, u, Item(u.qid, raw), u.existing)
                if data:
                    jobs.append((u, data))
                else:
                    counts["unchanged"] += 1
            counts.update(parallel_map(write, jobs))
            ready.update(u.qid for u in batch)
            if counts.total() % 500 < len(batch):
                log.info(
                    "%s %s %d/%d %s",
                    spec.country,
                    kind,
                    counts.total(),
                    len(current),
                    dict(counts),
                )
    return counts


def verify(spec: Spec, rows: list[Unit], known: list[Territory]) -> int:
    """Check that the published hierarchy matches the resolved inventory in cadre."""
    index = by_qid(known)
    seen: set[int] = set()
    errors = []
    for row in rows:
        if not row.ready:
            continue
        item = index.get(row.qid)
        parent = index.get(row.parent)
        old = row.existing
        population = (
            old.population if old and old.population is not None else row.population
        )
        if (
            not item
            or not parent
            or item.id in seen
            or (item.parent_id != parent.id and not row.rigour)
            or item.level.value != row.level
            or item.status.value != ("active" if row.rigour else row.status)
            or (not row.rigour and redated(row, item))
            or any(
                index.get(q) is not item
                for q, a in spec.aliases.items()
                if a.of == row.qid
            )
            or item.population != population
            or (old and item.id != old.id)
        ):
            errors.append(row.qid)
        else:
            seen.add(item.id)
    if errors:
        raise RuntimeError(
            f"{spec.country} {len(errors)} mismatches in cadre: {', '.join(errors[:10])}"
        )
    return len(seen)
