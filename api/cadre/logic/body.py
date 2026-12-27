"""Bodies: reading, writing and merging them by record key."""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from functools import partial
from typing import Any

from rigour.dates import ended_before
from rigour.langs import LangStr
from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, InvalidWrite
from cadre.logic import coded, dates
from cadre.logic.fact import facts_of, repick, save_with_facts
from cadre.logic.merge import merge_by_refs, resolve_target
from cadre.logic.operation import Operation
from cadre.logic.reconcile.index import index_body
from cadre.logic.reconcile.query import reconcile_rows, search
from cadre.logic.record import (
    Saved,
    WriteTarget,
    delete_resource,
    get_resource,
    get_resource_by_key,
    page_resources,
    records_for,
    resolve_ref,
    resolve_refs,
    sort_order,
)
from cadre.logic.tenure.write import repick_tenures_of_body
from cadre.logic.term import check_calendar_merge
from cadre.logic.territory import expand_territories
from cadre.logic.text import require_label
from cadre.model import Body, Status, body_table, body_type_table, territory_table
from cadre.shapes.body import BodyDetail, BodyHit, BodyRead, BodyWrite
from cadre.shapes.common import ListSort, RecordRef, SortOrder
from cadre.shapes.reconcile import ReconcileQuery

RESOURCE = body_table.name
# How many bodies the status sweep reads and commits at once.
SWEEP_BATCH = 100


async def get_body(conn: AsyncConnection, body_id: int) -> Body:
    return Body(**await get_resource(conn, body_table, body_id))


async def get_body_by_key(conn: AsyncConnection, namespace: str, key: str) -> Body:
    return Body(**await get_resource_by_key(conn, body_table, namespace, key))


async def list_bodies(
    conn: AsyncConnection,
    limit: int,
    offset: int,
    *,
    territories: list[int] | None = None,
    body_types: list[str] | None = None,
    parents: list[int] | None = None,
    aligned: bool | None = None,
    query: str | None = None,
    sort: ListSort | None = None,
    order: SortOrder = SortOrder.asc,
) -> tuple[list[Body], int]:
    """List bodies, optionally filtered by territory, body type, parent and a search
    of the reconcile index.

    Several values of one filter widen the match; different filters narrow it.
    `aligned` keeps the bodies that have a type, or with false those that do not.
    """
    conditions: list[ColumnElement[bool]] = []
    if territories:
        conditions.append(body_table.c.territory_id.in_(territories))
    if body_types:
        conditions.append(body_table.c.body_type_code.in_(body_types))
    if parents:
        conditions.append(body_table.c.parent_id.in_(parents))
    if aligned is not None:
        type_code = body_table.c.body_type_code
        conditions.append(type_code.is_not(None) if aligned else type_code.is_(None))
    if query and (found := search(body_table, query)) is not None:
        conditions.append(found)
    rows, total = await page_resources(
        conn, body_table, conditions, limit, offset, sort_order(body_table, sort, order)
    )
    return [Body(**row) for row in rows], total


async def write_body(
    conn: AsyncConnection,
    namespace: str | None,
    key: str | None,
    data: BodyWrite,
    op: Operation,
) -> Saved[Body]:
    """Create or update the body holding a record; returns it and whether created.

    Without a key, it creates one whose only record is its `ep` record.

    Only the fields the write gives are changed. A dissolution date the write
    changes, or a `same_as` merge brings, is carried into the tenures of the body's
    own positions.
    """
    target = WriteTarget.of(namespace, key, data.same_as)
    existing_id, merged = await resolve_target(
        conn, body_table, target, op, check_before=check_merge
    )
    stored = None if existing_id is None else await get_body(conn, existing_id)
    columns = data.given(creating=existing_id is None)
    refs = {
        "territory": (territory_table.name, "territory_id"),
        "receiving_territory": (territory_table.name, "receiving_territory_id"),
        "parent": (RESOURCE, "parent_id"),
    }
    await resolve_refs(conn, columns, refs)
    if existing_id is not None and columns.get("parent_id") is not None:
        await check_parent_not_below(conn, existing_id, columns["parent_id"])
    await coded.check_codes(conn, columns, {"body_type_code": body_type_table})
    row, created = await save_with_facts(
        conn,
        body_table,
        existing_id,
        columns,
        target,
        data.facts,
        op,
        pick=partial(pick_body_columns, now=datetime.now(UTC)),
    )
    body = Body(**row)
    moved = stored is not None and stored.dissolution_date != body.dissolution_date
    if merged or moved:
        await repick_tenures_of_body(conn, body.id)
    await index_body(conn, body.id)
    return Saved(body, created)


def pick_body_columns(
    facts: Mapping[str, Sequence[LangStr]], columns: Mapping[str, Any], now: datetime
) -> dict[str, Any]:
    """Pick a body's dissolution, and its label from its names when it has none.

    Bind `now` with `functools.partial` to pass this as a `Pick`.
    """
    picked = pick_dissolution(facts, columns, now)
    if columns.get("label") is None:
        picked["label"] = require_label(facts, "body")
    return picked


def pick_dissolution(
    facts: Mapping[str, Sequence[LangStr]], columns: Mapping[str, Any], now: datetime
) -> dict[str, Any]:
    """Pick a body's or a position's dissolution date, and the status it implies.

    The date is the latest of the most precise `dissolutionDate` values, so of two
    dates the one that ends tenures later wins. Once it has passed the resource is
    dissolved; a date still to come changes nothing, and `cadre reprocess` picks
    again when the day arrives.
    A resource the stored date dissolved returns to active when the date is gone
    or no longer past, while a `dissolved` written with no date behind it stands.
    A historical resource stays historical whatever its date.
    """
    date = dates.latest(facts.get("dissolutionDate", []))
    picked: dict[str, Any] = {"dissolution_date": date}
    status = columns.get("status")
    if status == Status.historical:
        return picked
    stored = columns.get("dissolution_date")
    if date is not None and ended_before(date, now):
        picked["status"] = Status.dissolved.value
    elif (
        status == Status.dissolved and stored is not None and ended_before(stored, now)
    ):
        picked["status"] = Status.active.value
    return picked


async def refresh_body(conn: AsyncConnection, body_id: int) -> None:
    """Repick and reindex a body whose facts changed outside a write.

    The tenures of its own positions are repicked too when its dissolution date
    moved.
    """
    stored = await get_body(conn, body_id)
    pick = partial(pick_body_columns, now=datetime.now(UTC))
    await repick(conn, body_table, [body_id], pick)
    await index_body(conn, body_id)
    if (await get_body(conn, body_id)).dissolution_date != stored.dissolution_date:
        await repick_tenures_of_body(conn, body_id)


async def refresh_body_statuses(conn: AsyncConnection, now: datetime) -> int:
    """Repick every live body, so that its dissolution is as of `now`.

    For `cadre reprocess`: a write picks the status against the day it is made, so
    a body whose dissolution date goes by is only dissolved here, and a column
    added after the facts were written is only filled here. The tenures in a body
    whose columns move are not repicked here; the tenure sweep that follows reads
    the columns. Commits after each batch. Returns how many bodies changed.
    """
    changed = 0
    after = 0
    pick = partial(pick_body_columns, now=now)
    while True:
        stmt = (
            select(body_table.c.id)
            .where(body_table.c.id > after, body_table.c.merged_into_id.is_(None))
            .order_by(body_table.c.id)
            .limit(SWEEP_BATCH)
        )
        ids = list((await conn.scalars(stmt)).all())
        if not ids:
            return changed
        changed += await repick(conn, body_table, ids, pick)
        await conn.commit()
        after = ids[-1]


async def read_bodies(conn: AsyncConnection, bodies: list[Body]) -> list[BodyRead]:
    """Build read shapes for several bodies with one query for their records."""
    records = await records_for(conn, RESOURCE, [b.id for b in bodies])
    return [BodyRead.of(b, records[b.id]) for b in bodies]


async def reconcile_bodies(
    conn: AsyncConnection, query: ReconcileQuery
) -> tuple[list[BodyHit], int]:
    """Rank bodies against the query; returns one page of hits and the total."""
    like = None
    if query.like is not None:
        like = await resolve_ref(conn, RESOURCE, query.like, ("body", "like"))
    scope = await expand_territories(conn, query.territory, query.territory_scope)
    rows, scores, total = await reconcile_rows(conn, body_table, query, scope, like)
    reads = await read_bodies(conn, [Body(**row) for row in rows])
    return [BodyHit(**r.model_dump(), score=scores[r.id]) for r in reads], total


async def read_body(conn: AsyncConnection, body: Body) -> BodyDetail:
    """Build the read shape of one body, with its live facts."""
    read = (await read_bodies(conn, [body]))[0]
    facts = await facts_of(conn, RESOURCE, body.id)
    return BodyDetail(**read.model_dump(), facts=facts)


async def delete_body(conn: AsyncConnection, body_id: int, op: Operation) -> None:
    """Delete a body and its records, unless something still refers to it."""
    await delete_resource(conn, body_table, body_id, op)


async def merge_bodies(
    conn: AsyncConnection, refs: Sequence[RecordRef], op: Operation
) -> Body:
    """Merge the bodies holding the records into one; returns the survivor.

    The survivor's columns are repicked from the facts the losers brought, and the
    tenures of its positions follow its dissolution date.
    """
    survivor = await merge_by_refs(conn, body_table, refs, op, check_before=check_merge)
    await refresh_body(conn, survivor)
    await repick_tenures_of_body(conn, survivor)
    return Body(**await get_resource(conn, body_table, survivor))


async def check_merge(conn: AsyncConnection, ids: Sequence[int]) -> None:
    """Refuse to merge a body with one above it, such as a committee with its chamber.

    Repointing the loser's children would put the survivor below itself.
    """
    await check_calendar_merge(conn, ids)
    for body_id in ids:
        above = await bodies_above(conn, body_id) & set(ids)
        if above:
            raise Conflict(f"Body {min(above)} is above body {body_id}")


async def bodies_above(conn: AsyncConnection, body_id: int) -> set[int]:
    """Return the ids of every body above one, its parent's parent and so on.

    One query; the walk stops at a repeat, so a cycle in stored data still returns.
    """
    table = body_table
    first = select(table.c.parent_id).where(
        table.c.id == body_id, table.c.parent_id.is_not(None)
    )
    up = first.cte(recursive=True)
    step = select(table.c.parent_id).where(
        table.c.id == up.c.parent_id, table.c.parent_id.is_not(None)
    )
    up = up.union(step)
    return set((await conn.scalars(select(up.c.parent_id))).all())


async def check_parent_not_below(
    conn: AsyncConnection, body_id: int, parent_id: int
) -> None:
    """Raise `InvalidWrite` if the parent is the body itself or below it."""
    if parent_id == body_id or body_id in await bodies_above(conn, parent_id):
        msg = f"Body {parent_id} is the body itself or below it"
        raise InvalidWrite(msg, loc=("body", "parent"))
