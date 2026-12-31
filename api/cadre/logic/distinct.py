"""Distinctions: pairs of resources that someone decided are not one.

A split marks its two sides, and any two resources can be marked. Merges, folds and
the search for doubles leave a marked pair apart until a person lifts the mark. The mark names the `ep` records of
the two, so it is read through whatever resources hold those records now.
"""

from collections.abc import Collection, Sequence

from sqlalchemy import Integer, Table, cast, delete, insert, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, InvalidWrite, NotFound
from cadre.keys import NAMESPACE_EP
from cadre.logic.operation import Operation
from cadre.model import distinction_table, record_table
from cadre.shapes.common import RecordRef

# Two resource ids, in either order.
Pair = frozenset[int]


async def lock_rows(conn: AsyncConnection, table: Table, ids: Collection[int]) -> None:
    """Hold the resources until the commit, so that no pair is marked while it merges."""
    stmt = select(table.c.id).where(table.c.id.in_(ids)).order_by(table.c.id)
    await conn.execute(stmt.with_for_update())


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


async def check_not_from(
    conn: AsyncConnection, resource: str, target: int, refs: Collection[RecordRef]
) -> None:
    """Refuse to move the `ep` record of a resource to one it is marked distinct from."""
    marks = distinction_table
    moving = [int(ref.key) for ref in refs if ref.namespace == NAMESPACE_EP]
    own = await own_ids(conn, resource, [target])
    stmt = select(marks.c.low_id, marks.c.high_id).where(
        marks.c.resource == resource,
        or_(
            marks.c.low_id.in_(moving) & marks.c.high_id.in_(own),
            marks.c.low_id.in_(own) & marks.c.high_id.in_(moving),
        ),
    )
    row = (await conn.execute(stmt.limit(1))).first()
    if row is not None:
        a, b = row
        raise Conflict(f"{resource.capitalize()} {a} and {b} are marked distinct")


async def keep_marks(
    conn: AsyncConnection, resource: str, sides: Sequence[int], others: Collection[int]
) -> None:
    """Mark both sides of a split distinct from what the resource was before it.

    A mark sits on an `ep` record, so without this it would hold for one side only.
    """
    for side in sides:
        for other in others:
            if side != other and not await distinct_pairs(
                conn, resource, [side, other]
            ):
                await mark_distinct(conn, resource, side, other)


async def set_distinct(
    conn: AsyncConnection, table: Table, resource_id: int, other_id: int, op: Operation
) -> None:
    """Mark two live resources distinct, for a pair told apart without a split.

    A pair already marked is left as it is.
    """
    resource = table.name
    if resource_id == other_id:
        msg = f"A {resource} can't be distinct from itself"
        raise InvalidWrite(msg, loc=("path", "other_id"))
    if await distinct_pairs(conn, resource, [resource_id, other_id]):
        return
    await mark_distinct(conn, resource, resource_id, other_id)
    op.touch(resource, resource_id)
    op.touch(resource, other_id)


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
