"""Territories: reading, writing and merging them by record key."""

from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any, NamedTuple

from cachetools import TTLCache
from rigour.dates import prefix_interval
from rigour.langs import LangStr
from rigour.territories import get_territory as get_rigour_territory
from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre import settings
from cadre.exc import Conflict, InvalidWrite
from cadre.keys import NAMESPACE_EP, NAMESPACE_RIGOUR
from cadre.logic.fact import (
    FactRow,
    add_facts,
    facts_of,
    record_join,
    retire_derived_facts,
)
from cadre.logic.operation import Operation
from cadre.logic.reconcile.index import index_territory
from cadre.logic.reconcile.query import reconcile_rows, search
from cadre.logic.record import (
    Saved,
    WriteTarget,
    mark_changed,
    records_for,
    resolve_ref,
    resolve_refs,
    sort_order,
)
from cadre.logic.resource import Resource
from cadre.logic.tenure.write import repick_tenures_of_positions
from cadre.logic.text import require_label
from cadre.model import (
    Level,
    Rank,
    Status,
    Territory,
    fact_table,
    position_table,
    record_table,
    territory_table,
)
from cadre.shapes.common import ListSort, RecordRef, SortOrder
from cadre.shapes.reconcile import ReconcileQuery, TerritoryScope
from cadre.shapes.territory import (
    TerritoryDetail,
    TerritoryFields,
    TerritoryHit,
    TerritoryRead,
    TerritorySplit,
    TerritoryWrite,
)

RESOURCE = territory_table.name
# Territory rows for readers that can be a few seconds behind. Expiry keeps it to
# what was read lately; the size is only a backstop.
TERRITORY_ROWS: TTLCache[int, Territory] = TTLCache(
    maxsize=100_000, ttl=settings.POLICY_TTL
)
# From the widest level down; a territory's level is never above its parent's.
LEVELS = list(Level)
# A null parent marks a root, so a merge never fills it from the loser: that would move
# one of rigour's roots below another territory. Nor does it fill the dissolution date: a
# territory in use absorbs one that was dissolved and goes on.
NEVER_FILLED = frozenset({"parent_id", "dissolution_date"})


class HierarchyFault(NamedTuple):
    """A rule of the hierarchy a territory breaks, and the field of a write it blames."""

    field: str
    message: str


async def check_merge(conn: AsyncConnection, ids: Sequence[int]) -> None:
    """Refuse a merge with an ancestor, or one that would merge away rigour's own.

    Repointing the loser's children would put the survivor below itself.
    """
    for territory_id in ids:
        above = await territories_above(conn, territory_id) & set(ids)
        if above:
            msg = f"Territory {min(above)} is above territory {territory_id}"
            raise Conflict(msg)
    stmt = (
        select(record_table.c.resource_id)
        .where(
            record_table.c.resource == RESOURCE,
            record_table.c.namespace == NAMESPACE_RIGOUR,
            record_table.c.resource_id.in_(ids[1:]),
        )
        .limit(1)
    )
    rigour = await conn.scalar(stmt)
    if rigour is not None:
        msg = f"Territory {rigour} is one of rigour's and is never merged away"
        raise Conflict(msg)


async def check_merged_survivor(conn: AsyncConnection, survivor: int) -> None:
    """Refuse a merge whose survivor breaks a rule of the hierarchy."""
    fault = await find_hierarchy_fault(conn, survivor)
    if fault is not None:
        raise Conflict(fault.message)


TERRITORIES = Resource(
    territory_table,
    Territory,
    check_before=check_merge,
    check_after=check_merged_survivor,
    never_filled=NEVER_FILLED,
)


async def get_territory(conn: AsyncConnection, territory_id: int) -> Territory:
    return await TERRITORIES.get(conn, territory_id)


async def get_territory_by_key(
    conn: AsyncConnection, namespace: str, key: str
) -> Territory:
    return await TERRITORIES.get_by_key(conn, namespace, key)


async def list_territories(
    conn: AsyncConnection,
    limit: int,
    offset: int,
    *,
    levels: list[Level] | None = None,
    parents: list[int] | None = None,
    query: str | None = None,
    sort: ListSort | None = None,
    order: SortOrder = SortOrder.asc,
) -> tuple[list[Territory], int]:
    """List territories, optionally filtered by level, parent and a search of the
    reconcile index.

    Several values of one filter widen the match; different filters narrow it. A
    parent filter lists direct children only.
    """
    conditions: list[ColumnElement[bool]] = []
    if levels:
        conditions.append(territory_table.c.level.in_(levels))
    if parents:
        conditions.append(territory_table.c.parent_id.in_(parents))
    if query and (found := search(territory_table, query)) is not None:
        conditions.append(found)
    return await TERRITORIES.page(
        conn,
        conditions,
        limit=limit,
        offset=offset,
        order=sort_order(territory_table, sort, order),
    )


async def write_territory(
    conn: AsyncConnection,
    namespace: str | None,
    key: str | None,
    data: TerritoryWrite,
    op: Operation,
) -> Saved[Territory]:
    """Create or update the territory holding a record; returns it and whether created.

    Without a key, it creates one whose only record is its `ep` record.

    Only the fields the write gives are changed. A change to the code, label or
    parent re-derives the facts of the positions in the territory or below it, which
    the operation's account authors. A dissolution, or a merge, is carried into the
    tenures of its own positions.
    """
    target = WriteTarget.of(namespace, key, data.same_as)
    existing_id, merged = await TERRITORIES.resolve(conn, target, op)
    stored = None if existing_id is None else await get_territory(conn, existing_id)
    columns = await territory_columns(conn, data, existing_id)
    check_dissolution(columns, stored)
    territory, created = await TERRITORIES.save(
        conn,
        existing_id,
        columns,
        target,
        data.facts,
        op,
        pick=pick_territory_columns,
    )
    await check_hierarchy(conn, territory.id)
    if stored is not None and chain_link(stored) != chain_link(territory):
        await derive_positions_below(conn, territory.id, op.account.id)
    if merged or (
        stored is not None
        and (stored.status, stored.dissolution_date)
        != (territory.status, territory.dissolution_date)
    ):
        await repick_tenures_in(conn, territory.id)
    await index_territory(conn, territory.id)
    return Saved(territory, created)


async def territory_columns(
    conn: AsyncConnection, data: TerritoryFields, existing_id: int | None
) -> dict[str, Any]:
    """Return the columns a write gives a territory, a new one without an
    `existing_id`."""
    columns = data.given(creating=existing_id is None)
    await resolve_refs(conn, columns, {"parent": (RESOURCE, "parent_id")})
    if existing_id is not None and columns.get("parent_id") is not None:
        await check_parent_not_below(conn, existing_id, columns["parent_id"])
    if columns.get("code") is not None:
        await check_code_free(conn, columns["code"], existing_id)
    return columns


def check_dissolution(columns: dict[str, Any], stored: Territory | None) -> None:
    """Refuse an unreadable dissolution date, or one on a territory still in use.

    A write that only gives a dissolved territory another status clears its date.
    """
    held = {} if stored is None else stored.model_dump()
    if columns.get("status", Status.dissolved) != Status.dissolved:
        columns.setdefault("dissolution_date", None)
    date = columns.get("dissolution_date", held.get("dissolution_date"))
    if date is None:
        return
    loc = ("body", "dissolution_date")
    try:
        prefix_interval(date)
    except ValueError as exc:
        raise InvalidWrite("Use YYYY, YYYY-MM or YYYY-MM-DD", loc=loc) from exc
    if columns.get("status", held.get("status")) != Status.dissolved:
        raise InvalidWrite("Only a dissolved territory has this date", loc=loc)


async def repick_tenures_in(conn: AsyncConnection, territory_id: int) -> None:
    """Recompute the ends of the tenures in a territory's own positions.

    Those of the territories below it are left alone: a dissolved county's towns
    mostly go on.
    """
    stmt = select(position_table.c.id).where(
        position_table.c.territory_id == territory_id
    )
    await repick_tenures_of_positions(conn, list((await conn.scalars(stmt)).all()))


async def check_hierarchy(conn: AsyncConnection, territory_id: int) -> None:
    """Refuse a write that leaves the territory breaking a rule of the hierarchy."""
    fault = await find_hierarchy_fault(conn, territory_id)
    if fault is not None:
        raise InvalidWrite(fault.message, loc=("body", fault.field))


def chain_link(territory: Territory) -> tuple[str | None, str, int | None]:
    """Return what the derived facts of positions read from a territory on a chain."""
    return territory.code, territory.label, territory.parent_id


def pick_territory_columns(
    facts: Mapping[str, Sequence[LangStr]], columns: Mapping[str, Any]
) -> dict[str, Any]:
    """Pick a territory's label from its names when it has none."""
    if columns.get("label") is not None:
        return {}
    return {"label": require_label(facts, "territory")}


async def find_hierarchy_fault(
    conn: AsyncConnection, territory_id: int
) -> HierarchyFault | None:
    """Return the first rule of the hierarchy the territory breaks, or None.

    Its level is not above its parent's, no child's level is above its own, and its
    chain ends in a territory rigour knows. Checking one step up and one step down
    keeps the levels in order along every chain. Run after a write and on a merge's
    survivor, the only changes that can break the rules: a territory with children is
    never deleted.
    """
    table = territory_table
    parent = table.alias("parent")
    stmt = (
        select(table.c.level, parent.c.id, parent.c.level)
        .select_from(table.outerjoin(parent, parent.c.id == table.c.parent_id))
        .where(table.c.id == territory_id)
    )
    level, parent_id, parent_level = (await conn.execute(stmt)).one()
    rank = LEVELS.index(Level(level))
    if parent_id is not None and rank < LEVELS.index(Level(parent_level)):
        msg = (
            f"A {level} territory cannot sit below {parent_level} territory {parent_id}"
        )
        return HierarchyFault("parent", msg)
    children = select(table.c.id, table.c.level).where(
        table.c.parent_id == territory_id, table.c.merged_into_id.is_(None)
    )
    for child_id, child_level in await conn.execute(children):
        if LEVELS.index(Level(child_level)) < rank:
            msg = f"Territory {child_id} is {child_level}, above a {level} parent"
            return HierarchyFault("level", msg)
    if not await chain_ends_in_rigour(conn, territory_id):
        msg = (
            f"Territory {territory_id} has no rigour territory at the top of its chain"
        )
        return HierarchyFault("parent", msg)
    return None


async def chain_ends_in_rigour(conn: AsyncConnection, territory_id: int) -> bool:
    """Tell whether the top of the territory's chain holds a record rigour knows."""
    chain = {territory_id} | await territories_above(conn, territory_id)
    stmt = select(record_table.c.key).where(
        record_table.c.resource == RESOURCE,
        record_table.c.namespace == NAMESPACE_RIGOUR,
        record_table.c.resource_id.in_(
            select(territory_table.c.id).where(
                territory_table.c.id.in_(chain), territory_table.c.parent_id.is_(None)
            )
        ),
    )
    return any(get_rigour_territory(key) for key in await conn.scalars(stmt))


async def check_code_free(
    conn: AsyncConnection, code: str, territory_id: int | None
) -> None:
    stmt = select(territory_table.c.id).where(territory_table.c.code == code)
    holder = await conn.scalar(stmt)
    if holder is not None and holder != territory_id:
        msg = f"Code {code!r} belongs to territory {holder}"
        raise InvalidWrite(msg, loc=("body", "code"))


async def read_territories(
    conn: AsyncConnection, territories: list[Territory]
) -> list[TerritoryRead]:
    """Build read shapes for several territories with one query for their records."""
    records = await records_for(conn, RESOURCE, [t.id for t in territories])
    return [TerritoryRead.of(t, records[t.id]) for t in territories]


async def reconcile_territories(
    conn: AsyncConnection, query: ReconcileQuery
) -> tuple[list[TerritoryHit], int]:
    """Rank territories against the query; returns one page of hits and the total."""
    like = None
    if query.like is not None:
        like = await resolve_ref(conn, RESOURCE, query.like, ("body", "like"))
    scope = await expand_territories(conn, query.territory, query.territory_scope)
    rows, scores, total = await reconcile_rows(
        conn, territory_table, query, scope, like
    )
    reads = await read_territories(conn, [Territory(**row) for row in rows])
    hits = [TerritoryHit(**r.model_dump(), score=scores[r.id]) for r in reads]
    return hits, total


async def read_territory(
    conn: AsyncConnection, territory: Territory
) -> TerritoryDetail:
    """Build the read shape of one territory, with its live facts."""
    read = (await read_territories(conn, [territory]))[0]
    facts = await facts_of(conn, RESOURCE, territory.id)
    return TerritoryDetail(**read.model_dump(), facts=facts)


async def delete_territory(
    conn: AsyncConnection, territory_id: int, op: Operation
) -> None:
    """Delete a territory and its records, unless something still refers to it."""
    await TERRITORIES.delete(conn, territory_id, op)


async def merge_territories(
    conn: AsyncConnection, refs: Sequence[RecordRef], op: Operation
) -> Territory:
    """Merge the territories holding the records into one; returns the survivor."""
    survivor = await TERRITORIES.merge_refs(conn, refs, op)
    await repick_tenures_in(conn, survivor)
    await index_territory(conn, survivor)
    return await TERRITORIES.get(conn, survivor)


async def split_territory(
    conn: AsyncConnection, territory_id: int, data: TerritorySplit, op: Operation
) -> Territory:
    """Move records of a territory to a new one; returns the new territory.

    The territories below it, and the bodies and positions in it, stay, since no
    record says whose they are. A record of rigour's stays too, as the territory is
    rigour's by it.
    """
    await get_territory(conn, territory_id)
    for i, ref in enumerate(data.records):
        if ref.namespace == NAMESPACE_RIGOUR:
            msg = f"Record {ref.namespace}/{ref.key} is rigour's and is never moved"
            raise Conflict(msg, loc=("body", "records", i))
    columns = await territory_columns(conn, data, None)
    check_dissolution(columns, None)
    created = await TERRITORIES.split(
        conn, territory_id, data.records, columns, op, pick=pick_territory_columns
    )
    await check_hierarchy(conn, created)
    for side in (territory_id, created):
        await index_territory(conn, side)
    return await get_territory(conn, created)


async def territories_above(conn: AsyncConnection, territory_id: int) -> set[int]:
    """Return the ids of every territory above one in the hierarchy, in one query.

    The walk stops at a repeat, so a cycle in stored data still returns.
    """
    table = territory_table
    first = select(table.c.parent_id).where(
        table.c.id == territory_id, table.c.parent_id.is_not(None)
    )
    up = first.cte(recursive=True)
    step = select(table.c.parent_id).where(
        table.c.id == up.c.parent_id, table.c.parent_id.is_not(None)
    )
    up = up.union(step)
    return set((await conn.scalars(select(up.c.parent_id))).all())


async def territories_below(conn: AsyncConnection, territory_id: int) -> set[int]:
    """Return the ids of every territory below one in the hierarchy, in one query."""
    table = territory_table
    first = select(table.c.id).where(table.c.parent_id == territory_id)
    down = first.cte(recursive=True)
    step = select(table.c.id).where(table.c.parent_id == down.c.id)
    down = down.union(step)
    return set((await conn.scalars(select(down.c.id))).all())


async def expand_territories(
    conn: AsyncConnection, territory_ids: Sequence[int], scope: TerritoryScope
) -> set[int]:
    """Widen query territories along the hierarchy, as far as the scope says."""
    expanded = set(territory_ids)
    for territory_id in territory_ids:
        expanded |= await territories_below(conn, territory_id)
        if scope == TerritoryScope.chain:
            expanded |= await territories_above(conn, territory_id)
    return expanded


async def check_parent_not_below(
    conn: AsyncConnection, territory_id: int, parent_id: int
) -> None:
    """Raise `InvalidWrite` if the parent is the territory itself or below it."""
    if parent_id == territory_id or territory_id in await territories_above(
        conn, parent_id
    ):
        msg = f"Territory {parent_id} is the territory itself or below it"
        raise InvalidWrite(msg, loc=("body", "parent"))


type RowRead = Callable[[AsyncConnection, int], Awaitable[Territory]]
type ChainRead = Callable[[AsyncConnection, int], Awaitable[list[Territory]]]


async def walk_chain(
    conn: AsyncConnection, territory_id: int, read: RowRead
) -> list[Territory]:
    chain: list[Territory] = []
    seen: set[int] = set()
    next_id: int | None = territory_id
    while next_id is not None and next_id not in seen:
        seen.add(next_id)
        territory = await read(conn, next_id)
        chain.append(territory)
        next_id = territory.parent_id
    return chain


async def territory_chain(conn: AsyncConnection, territory_id: int) -> list[Territory]:
    """Return a territory and its ancestors, nearest first.

    Walks cadre's own parents, since the finer units below rigour's set are unknown
    to rigour. A repeat ends the walk, so a cycle in stored data still returns.
    Reads every row from the database: the chain for a write, which stores what it
    derives from it.
    """
    return await walk_chain(conn, territory_id, get_territory)


async def cached_territory(conn: AsyncConnection, territory_id: int) -> Territory:
    """Return a territory as this process read it at most `POLICY_TTL` seconds ago."""
    territory = TERRITORY_ROWS.get(territory_id)
    if territory is None:
        territory = TERRITORY_ROWS[territory_id] = await get_territory(
            conn, territory_id
        )
    return territory


async def cached_chain(conn: AsyncConnection, territory_id: int) -> list[Territory]:
    """Return a territory and its ancestors, nearest first, from rows kept a while.

    For exposure and the sweeps, which ask for the chains of many positions in few
    territories and only read: a territory write shows within `POLICY_TTL` seconds.
    Every territory is kept once, whatever the number of chains through it.
    """
    return await walk_chain(conn, territory_id, cached_territory)


def territory_facts(chain: Sequence[Territory]) -> list[FactRow]:
    """Derive the FtM `country` and `subnationalArea` rows of a territory chain.

    The country is the nearest territory whose code rigour marks as an FtM country
    value; every territory below it gives a `subnationalArea` with its label, nearest
    first, so a position in Munich reads `de` and Munich, Bavaria. A chain with no
    such territory gives areas only. Each row names its territory in
    `original_value` as `territory:<id>`. A label that several territories on the
    chain share, as a town and its district may, is given once, for the nearest: a
    record holds a value once, so a second row would never be stored.
    """
    rows: list[FactRow] = []
    labels: set[str] = set()
    for territory in chain:
        rigour = (
            None if territory.code is None else get_rigour_territory(territory.code)
        )
        if rigour is not None and rigour.is_ftm:
            rows.append(derived_row("country", rigour.code, territory))
            break
        if territory.label not in labels:
            labels.add(territory.label)
            rows.append(derived_row("subnationalArea", territory.label, territory))
    return rows


async def derive_positions_below(
    conn: AsyncConnection, territory_id: int, author: int
) -> int:
    """Re-derive the facts of the live positions in a territory or below it.

    For a change to a territory that the chains of those positions read. Returns how
    many positions changed.
    """
    scope = {territory_id} | await territories_below(conn, territory_id)
    stmt = select(position_table.c.id).where(
        position_table.c.territory_id.in_(scope),
        position_table.c.merged_into_id.is_(None),
    )
    ids = list((await conn.scalars(stmt)).all())
    return await derive_position_facts(conn, ids, author)


async def derive_position_facts(
    conn: AsyncConnection,
    position_ids: Sequence[int],
    author: int | None = None,
    chain_of: ChainRead = territory_chain,
) -> int:
    """Bring the derived facts of positions in line with their territory chains.

    For the writes that set a position's territory or change a territory on its
    chain, and for `cadre reprocess`, which catches up with the rest. A position
    whose live derived facts already match is left alone; the others have them
    replaced on their `ep` record. Without an `author`, the author of a position's
    latest derived fact, live or retired, writes the new ones, and a position that
    never had one is skipped. A write leaves `chain_of` alone, so the facts it
    stores come from the rows in its transaction; the sweep passes `cached_chain`.
    Returns how many positions changed.
    """
    stmt = select(position_table.c.id, position_table.c.territory_id).where(
        position_table.c.id.in_(position_ids)
    )
    territories = {row.id: row.territory_id for row in await conn.execute(stmt)}
    derived = (
        select(
            record_table.c.resource_id,
            fact_table.c.namespace,
            fact_table.c.key,
            fact_table.c.property,
            fact_table.c.value,
            fact_table.c.original_value,
            fact_table.c.author,
            fact_table.c.deleted_at,
        )
        .join(record_table, record_join())
        .where(
            record_table.c.resource == position_table.name,
            record_table.c.resource_id.in_(list(territories)),
            fact_table.c.rank == Rank.derived.value,
        )
        .order_by(fact_table.c.id)
    )
    live: dict[int, set[tuple[Any, ...]]] = {pid: set() for pid in territories}
    authors: dict[int, int] = {}
    for row in await conn.execute(derived):
        authors[row.resource_id] = row.author
        if row.deleted_at is None:
            claim = (row.namespace, row.key, row.property, row.value)
            live[row.resource_id].add((*claim, row.original_value))
    chains: dict[int, list[Territory]] = {}
    changed = 0
    for position_id, territory_id in sorted(territories.items()):
        if territory_id not in chains:
            chains[territory_id] = await chain_of(conn, territory_id)
        rows = territory_facts(chains[territory_id])
        own = RecordRef(namespace=NAMESPACE_EP, key=str(position_id))
        wanted = {
            (own.namespace, own.key, r.prop, r.value, r.original_value) for r in rows
        }
        writer = author if author is not None else authors.get(position_id)
        if live[position_id] == wanted or writer is None:
            continue
        await retire_derived_facts(conn, position_table, position_id)
        await add_facts(conn, position_table.name, own, rows, writer)
        await mark_changed(conn, position_table, [position_id])
        changed += 1
    return changed


def derived_row(prop: str, value: str, territory: Territory) -> FactRow:
    return FactRow(
        prop=prop,
        value=value,
        original_value=f"territory:{territory.id}",
        rank=Rank.derived,
    )
