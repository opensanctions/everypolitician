"""Moving records out of a resource, the row operations behind a split.

A split is an operation of its own, not the undoing of a merge: it takes the resource
as it stands and moves the records it names, with the facts on them, to a new one.
What names the resource by a record follows that record; what names it by id stays,
and is moved by writing it.
"""

from collections.abc import Sequence

from sqlalchemy import Table, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, InvalidWrite, NotFound
from cadre.keys import NAMESPACE_EP
from cadre.logic.coded import noun
from cadre.logic.operation import Operation
from cadre.logic.record import resolve_records
from cadre.model import record_table
from cadre.shapes.common import RecordRef


async def check_leaving(
    conn: AsyncConnection, table: Table, source: int, refs: Sequence[RecordRef]
) -> None:
    """Refuse records that are not the resource's to give away.

    Its own `ep` record never leaves, so something always remains. The row stays
    locked, so that no other split or merge moves the records meanwhile.
    """
    await conn.execute(select(table.c.id).where(table.c.id == source).with_for_update())
    if not refs:
        msg = "A split needs at least one record to move"
        raise InvalidWrite(msg, loc=("body", "records"))
    held = await resolve_records(conn, table.name, refs)
    for i, ref in enumerate(refs):
        loc = ("body", "records", i)
        name = f"{ref.namespace}/{ref.key}"
        if ref == RecordRef(namespace=NAMESPACE_EP, key=str(source)):
            msg = f"Record {name} is the {noun(table)}'s own and stays with it"
            raise InvalidWrite(msg, loc=loc)
        if ref not in held:
            raise NotFound(f"No {noun(table)} holds the record {name}", loc=loc)
        if held[ref] != source:
            msg = f"Record {name} is attached to {noun(table)} {held[ref]}"
            raise Conflict(msg, loc=loc)


async def move_records(
    conn: AsyncConnection,
    table: Table,
    source: int,
    target: int,
    refs: Sequence[RecordRef],
    op: Operation,
) -> None:
    """Move records to another resource, and the tombstones they stand for with them.

    An `ep` record that is not the resource's own came from one merged into it. Its
    tombstone redirects to whatever holds that record.
    """
    pairs = {(ref.namespace, ref.key) for ref in refs}
    await conn.execute(
        update(record_table)
        .where(
            record_table.c.resource == table.name,
            tuple_(record_table.c.namespace, record_table.c.key).in_(pairs),
        )
        .values(resource_id=target)
    )
    tombstones = [int(ref.key) for ref in refs if ref.namespace == NAMESPACE_EP]
    if tombstones:
        await conn.execute(
            update(table)
            .where(table.c.id.in_(tombstones))
            .values(merged_into_id=target)
        )
    op.touch(table.name, source)
    op.touch(table.name, target)
    for namespace, key in sorted(pairs):
        op.move(table.name, RecordRef(namespace=namespace, key=key), source, target)
