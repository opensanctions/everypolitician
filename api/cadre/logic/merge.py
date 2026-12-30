"""Merging one resource into another of its type.

The resource with the lowest id survives. The records of the others move to it, so
their facts and the tenure ends that name them follow with no change; rows that name
a loser by id are repointed; each loser becomes a tombstone pointing at the survivor.
The judgement that two resources are one is a job's or a person's; the rules a
`Resource` carries only keep apart what a rule says is distinct, checked before
anything moves and again on the survivor, in the transaction that a refusal rolls
back. The operation behind a merge records the records it moved and the resources it
tombstoned, for the call's audit event.
"""

from typing import Any

from sqlalchemy import (
    Column,
    ColumnElement,
    PrimaryKeyConstraint,
    Table,
    UniqueConstraint,
    delete,
    select,
    tuple_,
    update,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.coded import referring_columns
from cadre.logic.operation import Operation
from cadre.logic.record import mark_changed
from cadre.logs import get_logger
from cadre.model import record_table

log = get_logger(__name__)

# Columns a merge never copies from the loser.
OWN = frozenset({"id", "merged_into_id", "created_at", "updated_at", "changed_at"})


async def merge_into(
    conn: AsyncConnection,
    table: Table,
    survivor: int,
    loser: int,
    never_filled: frozenset[str],
    op: Operation | None,
) -> None:
    resource = table.name
    moved = (
        update(record_table)
        .where(
            record_table.c.resource == resource,
            record_table.c.resource_id == loser,
        )
        .values(resource_id=survivor)
        .returning(record_table.c.namespace, record_table.c.key)
    )
    records = [(r.namespace, r.key) for r in await conn.execute(moved)]
    await fill_columns(conn, table, survivor, loser, never_filled)
    await repoint_references(conn, table, loser, survivor)
    tombstone = update(table).where(table.c.id == loser).values(merged_into_id=survivor)
    await conn.execute(tombstone)
    await mark_changed(conn, table, [survivor])
    if op is not None:
        op.touch(resource, survivor)
        op.touch(resource, loser)
        for namespace, key in records:
            op.move(namespace, key, loser, survivor)
    log.info(
        "Merged",
        resource=resource,
        survivor=survivor,
        loser=loser,
        records=[f"{namespace}/{key}" for namespace, key in records],
    )


async def fill_columns(
    conn: AsyncConnection,
    table: Table,
    survivor: int,
    loser: int,
    never_filled: frozenset[str],
) -> None:
    """Fill the survivor's null columns from the loser; its own values stay.

    A unique column, a territory's code, moves rather than copies: the loser releases
    it first.
    """
    stmt = select(table).where(table.c.id.in_([survivor, loser]))
    rows = {row.id: row._mapping for row in await conn.execute(stmt)}
    kept, gone = rows[survivor], rows[loser]
    fill = {
        c.name: gone[c.name]
        for c in table.columns
        if c.name not in OWN | never_filled
        and kept[c.name] is None
        and gone[c.name] is not None
    }
    if not fill:
        return
    released = {name: None for name in fill if table.c[name].unique}
    if released:
        await conn.execute(update(table).where(table.c.id == loser).values(**released))
    await conn.execute(update(table).where(table.c.id == survivor).values(**fill))


async def repoint_references(
    conn: AsyncConnection, table: Table, loser: int, survivor: int
) -> None:
    """Point every row that names the loser by id at the survivor.

    That covers the loser's children, a position's links and pages, and the tombstones
    of earlier merges into the loser, which so stay one hop from their survivor.
    """
    for column in referring_columns(table, cascading=True):
        await drop_collisions(conn, column, loser, survivor)
        stmt = update(column.table).where(column == loser).values({column: survivor})
        await conn.execute(stmt)


async def drop_collisions(
    conn: AsyncConnection, column: Column[Any], loser: int, survivor: int
) -> None:
    """Delete the loser's rows the survivor already has under a unique constraint.

    A successor link both positions carry, or a page both hold at one URL, would
    collide once repointed; the survivor's row wins.
    """
    other = column.table
    for constraint in other.constraints:
        if not isinstance(constraint, UniqueConstraint | PrimaryKeyConstraint):
            continue
        if not any(c is column for c in constraint.columns):
            continue
        rest = [c for c in constraint.columns if c is not column]
        condition: ColumnElement[bool]
        if rest:
            held = select(*rest).where(column == survivor)
            condition = tuple_(*rest).in_(held)
        else:
            condition = select(column).where(column == survivor).exists()
        await conn.execute(delete(other).where(column == loser, condition))
