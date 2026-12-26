"""Publish resolved current units without changing existing territory boundaries."""

import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import batched, groupby
from typing import Any
from urllib.parse import urlsplit

from cadet import CadreClient, Territory
from followthemoney import model
from pepkit import Cache
from pepkit.cadre.facts import FactBuilder
from pepkit.wikidata import Item

from jobs.wd_territories.inventory import Unit
from jobs.wd_territories.spec import Spec

TEST_URL = "https://api.test.everypolitician.org"
log = logging.getLogger(__name__)


def writable(url: str) -> bool:
    """Allow writes to the test server or a development cadre, never to production.

    Production is served over HTTPS only, so a plain-http URL is a local cadre.
    """
    url = url.rstrip("/")
    return url == TEST_URL or urlsplit(url).scheme == "http"


def payload(
    client: CadreClient, spec: Spec, unit: Unit, item: Item, old: Territory | None
) -> dict[str, Any]:
    """Preserve rigour names, and move an existing unit only into an inserted tier."""
    data: dict[str, Any] = {}
    note = f"wd_territories {spec.country} {unit.kind} {item.revision_url}"
    if unit.population is not None and (not old or old.population is None):
        data["population"] = unit.population
        note += f" P1082 ({unit.observed or 'undated'})"
    if not old or not (old.code or any(r.namespace == "rigour" for r in old.records)):
        names = FactBuilder(model["Territory"], item, origin="wd_territories")
        names.labels("name", item.labels)
        names.labels("alias", item.aliases)
        if not names.facts.get("name"):
            raise ValueError(f"No usable name for {unit.qid}")
        names.add("wikidataId", unit.qid)
        data["facts"] = names.facts
    if old and unit.refine:
        data["parent"] = client.ref("wikidata", unit.parent)
        note += f" moved into inserted tier {unit.parent}"
    if not old:
        data.update(
            parent=client.ref("wikidata", unit.parent),
            level=spec.kinds[unit.kind].level,
            status="active",
        )
        if unit.evidence and spec.membership:
            note += f" {unit.evidence} {spec.membership.source}"
        if override := spec.overrides.get(unit.qid):
            note += f" {override.note}"
    if data:
        data["audit"] = {"note": note}
    return data


def publish(
    client: CadreClient,
    cache: Cache,
    spec: Spec,
    rows: list[Unit],
    *,
    workers: int = 1,
    resume: bool = False,
) -> Counter[str]:
    """Write a resolved inventory parent first, using the revisions just inspected."""
    ready = {spec.root}
    counts: Counter[str] = Counter()
    current = [u for u in rows if not u.issue and u.status == "active"]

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
        return "refined" if unit.refine else "updated"

    # Kinds are already in dependency order. A batch never includes its own parent.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for kind, group in groupby(current, key=lambda u: u.kind):
            for batch in batched(group, 50):
                pending = []
                for u in batch:
                    if u.parent not in ready:
                        raise ValueError(f"Unverified parent {u.parent} for {u.qid}")
                    if (
                        resume
                        and not u.refine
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
                counts.update(pool.map(write, jobs))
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
    index = {r.key: t for t in known for r in t.records if r.namespace == "wikidata"}
    seen: set[int] = set()
    errors = []
    for row in rows:
        if row.issue or row.status != "active":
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
            or item.parent_id != parent.id
            or item.level.value != spec.kinds[row.kind].level
            or item.status.value != "active"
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
