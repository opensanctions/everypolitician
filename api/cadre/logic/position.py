"""Positions: reading, writing, merging and deleting them by record key."""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from functools import partial
from typing import Any

from rigour.langs import LangStr
from sqlalchemy import ColumnElement, delete, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, InvalidWrite, NotFound
from cadre.keys import NAMESPACE_EP
from cadre.logic import coded
from cadre.logic.body import pick_dissolution
from cadre.logic.fact import Pick, facts_of, retire_derived_facts
from cadre.logic.operation import Operation
from cadre.logic.reconcile.index import index_position
from cadre.logic.reconcile.query import reconcile_rows, search
from cadre.logic.record import (
    POSITION_END,
    Saved,
    WriteTarget,
    mark_changed,
    records_for,
    resolve_ref,
    resolve_refs,
    sort_order,
)
from cadre.logic.resource import Resource
from cadre.logic.tenure.write import repick_tenures_of_positions, separate_tenures
from cadre.logic.territory import (
    cached_chain,
    derive_position_facts,
    expand_territories,
    territory_chain,
)
from cadre.logic.text import require_label
from cadre.model import (
    Position,
    PositionSuccessor,
    Status,
    Territory,
    body_table,
    position_successor_table,
    position_table,
    position_type_table,
    territory_table,
)
from cadre.shapes.common import ListSort, RecordRef, SortOrder
from cadre.shapes.position import (
    PositionDetail,
    PositionFields,
    PositionHit,
    PositionRead,
    PositionSplit,
    PositionWrite,
    SuccessorWrite,
)
from cadre.shapes.reconcile import ReconcileQuery

RESOURCE = position_table.name
# How many positions the sweeps read and commit at once.
SWEEP_BATCH = 100


async def check_merge(conn: AsyncConnection, ids: Sequence[int]) -> None:
    """Refuse to merge a position with its successor, a position distinct by rule."""
    table = position_successor_table
    stmt = (
        select(table.c.predecessor_id, table.c.successor_id)
        .where(table.c.predecessor_id.in_(ids), table.c.successor_id.in_(ids))
        .limit(1)
    )
    link = (await conn.execute(stmt)).first()
    if link is not None:
        msg = f"Position {link.successor_id} succeeds position {link.predecessor_id}"
        raise Conflict(msg)


POSITIONS = Resource(position_table, Position, check_before=check_merge)


async def get_position(conn: AsyncConnection, position_id: int) -> Position:
    return await POSITIONS.get(conn, position_id)


async def get_position_by_key(
    conn: AsyncConnection, namespace: str, key: str
) -> Position:
    return await POSITIONS.get_by_key(conn, namespace, key)


async def list_positions(
    conn: AsyncConnection,
    limit: int,
    offset: int,
    *,
    territories: list[int] | None = None,
    bodies: list[int] | None = None,
    position_types: list[str] | None = None,
    aligned: bool | None = None,
    statuses: list[Status] | None = None,
    query: str | None = None,
    sort: ListSort | None = None,
    order: SortOrder = SortOrder.asc,
) -> tuple[list[Position], int]:
    """List positions, optionally filtered by territory, body, type, alignment,
    status and a search of the reconcile index.

    Several values of one filter widen the match; different filters narrow it.
    `aligned` keeps the positions that have a type, or with false those that do not.
    """
    table = position_table
    conditions: list[ColumnElement[bool]] = []
    if territories:
        conditions.append(table.c.territory_id.in_(territories))
    if bodies:
        conditions.append(table.c.body_id.in_(bodies))
    if position_types:
        conditions.append(table.c.position_type_code.in_(position_types))
    if aligned is not None:
        type_code = table.c.position_type_code
        conditions.append(type_code.is_not(None) if aligned else type_code.is_(None))
    if statuses:
        conditions.append(table.c.status.in_(statuses))
    if query and (found := search(table, query)) is not None:
        conditions.append(found)
    return await POSITIONS.page(
        conn,
        conditions,
        limit=limit,
        offset=offset,
        order=sort_order(table, sort, order),
    )


async def write_position(
    conn: AsyncConnection,
    namespace: str | None,
    key: str | None,
    data: PositionWrite,
    op: Operation,
) -> Saved[Position]:
    """Create or update the position holding a record; returns it and whether created.

    Without a key, it creates one whose only record is its `ep` record.

    Only the fields the write gives are changed, so a crawler re-sending a position
    leaves the type an alignment set alone. A write that leaves the territory empty
    takes the body's. A position in a historical territory is historical whatever
    the write says. The operation's account authors the facts derived from the
    territory. A dissolution date or a territory the write changes, or a `same_as`
    merge, is carried into the position's tenures.
    """
    target = WriteTarget.of(namespace, key, data.same_as)
    existing_id, merged = await POSITIONS.resolve(conn, target, op)
    stored = None if existing_id is None else await get_position(conn, existing_id)
    columns = await position_columns(conn, data, stored)
    territory_id: int = (
        columns["territory_id"]
        if stored is None
        else columns.get("territory_id", stored.territory_id)
    )
    chain = await territory_chain(conn, territory_id)
    position, created = await POSITIONS.save(
        conn,
        existing_id,
        columns,
        target,
        data.facts,
        op,
        pick=partial(
            pick_position_columns,
            historical=chain_is_historical(chain),
            now=datetime.now(UTC),
        ),
    )
    if merged or (
        stored is not None
        and (stored.dissolution_date, stored.territory_id)
        != (position.dissolution_date, position.territory_id)
    ):
        await repick_tenures_of_positions(conn, [position.id])
    if stored is None or stored.territory_id != position.territory_id:
        await derive_position_facts(conn, [position.id], op.account.id)
    else:
        await drop_merged_derived_facts(conn, position.id)
    await index_position(conn, position.id)
    return Saved(await get_position(conn, position.id), created)


async def position_columns(
    conn: AsyncConnection, data: PositionFields, stored: Position | None
) -> dict[str, Any]:
    """Return the columns a write gives a position, a new one without a `stored`."""
    columns = data.given(creating=stored is None)
    refs = {
        "territory": (territory_table.name, "territory_id"),
        "receiving_territory": (territory_table.name, "receiving_territory_id"),
        "body": (body_table.name, "body_id"),
    }
    await resolve_refs(conn, columns, refs)
    if "territory_id" in columns and columns["territory_id"] is None:
        body_id = columns.get("body_id")
        if "body_id" not in columns and stored is not None:
            body_id = stored.body_id
        if body_id is None:
            msg = "A position needs a territory, or a body to take it from"
            raise InvalidWrite(msg, loc=("body", "territory"))
        columns["territory_id"] = await body_territory(conn, body_id)
    await coded.check_codes(conn, columns, {"position_type_code": position_type_table})
    return columns


def chain_is_historical(chain: Sequence[Territory]) -> bool:
    """Tell whether a territory chain holds a historical territory at any depth."""
    return any(t.status == Status.historical for t in chain)


async def refresh_position(conn: AsyncConnection, position_id: int) -> None:
    """Repick and reindex a position whose facts changed outside a write.

    Its tenures are repicked too when its dissolution date moved.
    """
    stored = await get_position(conn, position_id)
    await POSITIONS.repick(conn, [position_id], await position_pick(conn, stored))
    await index_position(conn, position_id)
    position = await get_position(conn, position_id)
    if position.dissolution_date != stored.dissolution_date:
        await repick_tenures_of_positions(conn, [position_id])


async def position_pick(conn: AsyncConnection, position: Position) -> Pick:
    """Bind `pick_position_columns` to a position's territory chain, as of now."""
    chain = await territory_chain(conn, position.territory_id)
    return partial(
        pick_position_columns,
        historical=chain_is_historical(chain),
        now=datetime.now(UTC),
    )


async def body_territory(conn: AsyncConnection, body_id: int) -> int:
    stmt = select(body_table.c.territory_id).where(body_table.c.id == body_id)
    return int((await conn.execute(stmt)).scalar_one())


async def drop_merged_derived_facts(conn: AsyncConnection, position_id: int) -> None:
    """Retire the derived facts a merge brought along on the losers' records.

    The survivor's territory stands, so its own record's derived facts stay.
    """
    own = (NAMESPACE_EP, str(position_id))
    if await retire_derived_facts(conn, position_table, position_id, keep=own):
        await mark_changed(conn, position_table, [position_id])


def pick_position_columns(
    facts: Mapping[str, Sequence[LangStr]],
    columns: Mapping[str, Any],
    historical: bool,
    now: datetime,
) -> dict[str, Any]:
    """Pick a position's dissolution, its status, and its label when it has none.

    `historical` says whether the territory chain holds a historical territory; bind
    it and `now` with `functools.partial` to pass this as a `Pick`. It makes the
    position historical whatever was written or picked; otherwise the status
    follows the dissolution date as `pick_dissolution` has it, else stands as
    written.
    """
    picked = pick_dissolution(facts, columns, now)
    if historical:
        picked["status"] = Status.historical.value
    if columns.get("label") is None:
        picked["label"] = require_label(facts, "position")
    return picked


async def refresh_position_statuses(conn: AsyncConnection, now: datetime) -> int:
    """Repick every live position, so that its status is as of `now`.

    For `cadre reprocess`: a territory write does not touch the positions below it,
    so a territory that becomes historical is only carried into them here; a write
    picks the status against the day it is made, so a position whose dissolution
    date goes by is only dissolved here; and a column added after the facts were
    written is only filled here. The sweep never moves a position out of
    `historical`, since the status written before it is not kept. The tenures of a
    position whose columns move are not repicked here; the tenure sweep that
    follows reads the columns. Commits after each batch. Returns how many positions
    changed.
    """
    changed = 0
    after = 0
    while True:
        stmt = (
            select(position_table)
            .where(
                position_table.c.id > after,
                position_table.c.merged_into_id.is_(None),
            )
            .order_by(position_table.c.id)
            .limit(SWEEP_BATCH)
        )
        positions = [Position(**row._mapping) for row in await conn.execute(stmt)]
        if not positions:
            return changed
        historical: dict[bool, list[int]] = {True: [], False: []}
        for position in positions:
            chain = await cached_chain(conn, position.territory_id)
            historical[chain_is_historical(chain)].append(position.id)
        for flag, ids in historical.items():
            pick = partial(pick_position_columns, historical=flag, now=now)
            changed += await POSITIONS.repick(conn, ids, pick)
        await conn.commit()
        after = positions[-1].id


async def refresh_position_facts(conn: AsyncConnection) -> int:
    """Re-derive the facts of every live position whose territory chain moved.

    For `cadre reprocess`: catches up with what a territory write does not carry
    into its positions, such as a territory merge or a name retired from a
    territory, and restores derived facts retired by hand. Commits after each batch. Returns how many positions
    changed.
    """
    changed = 0
    after = 0
    while True:
        stmt = (
            select(position_table.c.id)
            .where(
                position_table.c.id > after,
                position_table.c.merged_into_id.is_(None),
            )
            .order_by(position_table.c.id)
            .limit(SWEEP_BATCH)
        )
        ids = list((await conn.scalars(stmt)).all())
        if not ids:
            return changed
        changed += await derive_position_facts(conn, ids, chain_of=cached_chain)
        await conn.commit()
        after = ids[-1]


async def delete_position(
    conn: AsyncConnection, position_id: int, op: Operation
) -> None:
    """Delete a position and its records, unless something still refers to it."""
    await POSITIONS.delete(conn, position_id, op)


async def merge_positions(
    conn: AsyncConnection, refs: Sequence[RecordRef], op: Operation
) -> Position:
    """Merge the positions holding the records into one; returns the survivor.

    The survivor's columns are repicked from the facts the losers brought, and its
    tenures follow its dissolution date.
    """
    survivor = await POSITIONS.merge_refs(conn, refs, op)
    await drop_merged_derived_facts(conn, survivor)
    await refresh_position(conn, survivor)
    await repick_tenures_of_positions(conn, [survivor])
    return await get_position(conn, survivor)


async def split_position(
    conn: AsyncConnection, position_id: int, data: PositionSplit, op: Operation
) -> Position:
    """Move records of a position to a new one; returns the new position.

    Tenures follow the records they name, and one that folds sources from both sides
    is taken apart. Pages and links to successors stay.
    """
    await get_position(conn, position_id)
    columns = await position_columns(conn, data, None)
    chain = await territory_chain(conn, columns["territory_id"])
    pick = partial(
        pick_position_columns,
        historical=chain_is_historical(chain),
        now=datetime.now(UTC),
    )
    created = await POSITIONS.split(
        conn, position_id, data.records, columns, op, pick=pick
    )
    await derive_position_facts(conn, [created], op.account.id)
    await separate_tenures(conn, POSITION_END, data.records, op)
    for side in (position_id, created):
        await refresh_position(conn, side)
    await repick_tenures_of_positions(conn, [position_id, created])
    return await get_position(conn, created)


async def read_positions(
    conn: AsyncConnection, positions: list[Position]
) -> list[PositionRead]:
    """Build read shapes for several positions with one query for their records."""
    records = await records_for(conn, RESOURCE, [p.id for p in positions])
    return [PositionRead.of(p, records[p.id]) for p in positions]


async def reconcile_positions(
    conn: AsyncConnection, query: ReconcileQuery
) -> tuple[list[PositionHit], int]:
    """Rank positions against the query; returns one page of hits and the total."""
    like = None
    if query.like is not None:
        like = await resolve_ref(conn, RESOURCE, query.like, ("body", "like"))
    scope = await expand_territories(conn, query.territory, query.territory_scope)
    rows, scores, total = await reconcile_rows(conn, position_table, query, scope, like)
    reads = await read_positions(conn, [Position(**row) for row in rows])
    hits = [PositionHit(**r.model_dump(), score=scores[r.id]) for r in reads]
    return hits, total


async def read_position(conn: AsyncConnection, position: Position) -> PositionDetail:
    """Build the read shape of one position, with its live facts."""
    read = (await read_positions(conn, [position]))[0]
    facts = await facts_of(conn, RESOURCE, position.id)
    return PositionDetail(**read.model_dump(), facts=facts)


async def write_successor(
    conn: AsyncConnection,
    namespace: str,
    key: str,
    data: SuccessorWrite,
    op: Operation,
) -> tuple[PositionSuccessor, bool]:
    """Link a position to the one that replaced it; returns the link and if it is new.

    The pair addresses the link, so a repeated write changes only the fields it gives.
    """
    predecessor = await get_position_by_key(conn, namespace, key)
    loc = ("body", "successor")
    successor_id = await resolve_ref(conn, RESOURCE, data.successor, loc)
    if successor_id == predecessor.id:
        raise InvalidWrite("A position cannot be its own successor", loc=loc)
    pair = {"predecessor_id": predecessor.id, "successor_id": successor_id}
    table = position_successor_table
    row, created, changed = await coded.upsert_by(conn, table, pair, data)
    if changed:
        await mark_changed(conn, position_table, [predecessor.id, successor_id])
        op.touch(RESOURCE, predecessor.id)
    return PositionSuccessor(**row), created


async def list_successors(
    conn: AsyncConnection, position_id: int
) -> list[PositionSuccessor]:
    """List the links to the positions that replaced this one."""
    table = position_successor_table
    await get_position(conn, position_id)
    stmt = (
        select(table)
        .where(table.c.predecessor_id == position_id)
        .order_by(table.c.successor_id)
    )
    return [PositionSuccessor(**row._mapping) for row in await conn.execute(stmt)]


async def list_predecessors(
    conn: AsyncConnection, position_id: int
) -> list[PositionSuccessor]:
    """List the links to the positions this one replaced."""
    table = position_successor_table
    await get_position(conn, position_id)
    stmt = (
        select(table)
        .where(table.c.successor_id == position_id)
        .order_by(table.c.predecessor_id)
    )
    return [PositionSuccessor(**row._mapping) for row in await conn.execute(stmt)]


async def delete_successor(
    conn: AsyncConnection, position_id: int, successor_id: int, op: Operation
) -> None:
    table = position_successor_table
    stmt = (
        delete(table)
        .where(
            table.c.predecessor_id == position_id,
            table.c.successor_id == successor_id,
        )
        .returning(table.c.predecessor_id)
    )
    if (await conn.execute(stmt)).one_or_none() is None:
        msg = f"Position {successor_id} is not a successor of position {position_id}"
        raise NotFound(msg)
    await mark_changed(conn, position_table, [position_id, successor_id])
    op.touch(RESOURCE, position_id)
