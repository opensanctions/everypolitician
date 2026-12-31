"""Distinctions: pairs of resources a split decided are not one.

A split marks its two sides, and merges, folds and the search for doubles leave a
marked pair apart until a person lifts the mark. The mark names the `ep` records of
the two, so it is read through whatever resources hold those records now.
"""

from collections.abc import Collection

from sqlalchemy import Integer, Table, cast, delete, insert, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, NotFound
from cadre.keys import NAMESPACE_EP
from cadre.logic.operation import Operation
from cadre.model import distinction_table, record_table

# Two resource ids, in either order.
Pair = frozenset[int]


async def own_ids(
    conn: AsyncConnection, resource: str, ids: Collection[int]
) -> dict[int, int]:
    """Map the ids the `ep` records on the resources stand for to their holders.

    Those are each resource's own id and the ids of what was merged into it.
    """
    stmt = select(cast(record_table.c.key, Integer), record_table.c.resource_id).where(
        record_table.c.resource == resource,
        record_table.c.namespace == NAMESPACE_EP,
        record_table.c.resource_id.in_(ids),
    )
    return {row[0]: row[1] for row in await conn.execute(stmt)}


async def distinct_pairs(
    conn: AsyncConnection, resource: str, ids: Collection[int]
) -> set[Pair]:
    """Return the pairs among the resources that are marked distinct."""
    table = distinction_table
    held = await own_ids(conn, resource, ids)
    stmt = select(table.c.low_id, table.c.high_id).where(
        table.c.resource == resource,
        table.c.low_id.in_(held),
        table.c.high_id.in_(held),
    )
    return {frozenset({held[a], held[b]}) for a, b in await conn.execute(stmt)}


async def distinct_from(
    conn: AsyncConnection, resource: str, resource_id: int
) -> list[int]:
    """List the live resources one resource is marked distinct from, by id."""
    table = distinction_table
    own = await own_ids(conn, resource, [resource_id])
    stmt = select(table.c.low_id, table.c.high_id).where(
        table.c.resource == resource,
        or_(table.c.low_id.in_(own), table.c.high_id.in_(own)),
    )
    others = {b if a in own else a for a, b in await conn.execute(stmt)}
    holders = select(record_table.c.resource_id).where(
        record_table.c.resource == resource,
        record_table.c.namespace == NAMESPACE_EP,
        record_table.c.key.in_([str(other) for other in others]),
    )
    return sorted(set((await conn.scalars(holders)).all()))


async def check_not_distinct(
    conn: AsyncConnection, resource: str, ids: Collection[int]
) -> None:
    """Refuse a merge that would rejoin a marked pair."""
    pairs = await distinct_pairs(conn, resource, ids)
    if pairs:
        a, b = min(sorted(pair) for pair in pairs)
        raise Conflict(f"{resource.capitalize()} {a} and {b} are marked distinct")


async def mark_distinct(conn: AsyncConnection, resource: str, a: int, b: int) -> None:
    low, high = sorted((a, b))
    stmt = insert(distinction_table).values(resource=resource, low_id=low, high_id=high)
    await conn.execute(stmt)


async def lift_distinction(
    conn: AsyncConnection, table: Table, resource_id: int, other_id: int, op: Operation
) -> None:
    """Remove the mark between two resources, so that they may be merged again."""
    resource = table.name
    marks = distinction_table
    held = await own_ids(conn, resource, [resource_id, other_id])
    a = [own for own, holder in held.items() if holder == resource_id]
    b = [own for own, holder in held.items() if holder == other_id]
    stmt = (
        delete(marks)
        .where(
            marks.c.resource == resource,
            or_(
                marks.c.low_id.in_(a) & marks.c.high_id.in_(b),
                marks.c.low_id.in_(b) & marks.c.high_id.in_(a),
            ),
        )
        .returning(marks.c.low_id)
    )
    if (await conn.execute(stmt)).first() is None:
        msg = f"{resource.capitalize()} {resource_id} is not marked distinct from {other_id}"
        raise NotFound(msg)
    op.touch(resource, resource_id)
    op.touch(resource, other_id)


async def forget_distinctions(
    conn: AsyncConnection, resource: str, resource_id: int
) -> None:
    """Remove every mark of a resource that is about to be deleted."""
    marks = distinction_table
    own = await own_ids(conn, resource, [resource_id])
    stmt = delete(marks).where(
        marks.c.resource == resource,
        or_(marks.c.low_id.in_(own), marks.c.high_id.in_(own)),
    )
    await conn.execute(stmt)
