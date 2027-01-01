"""Records, and the resources addressed through them.

A record is unique per (resource, namespace, key), so one external ID sits on at most
one live resource. Every resource also carries an `ep` record with its own serial ID,
written on creation, so the application's IDs are addressed like any other key.

The resource functions take the resource's table, whose name is the record's
`resource`, and hold the steps every record-addressed resource shares.
"""

from collections import defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Any, NamedTuple, Self

from sqlalchemy import (
    Column,
    ColumnElement,
    FromClause,
    RowMapping,
    Select,
    Table,
    UnaryExpression,
    delete,
    func,
    insert,
    nulls_last,
    select,
    tuple_,
    update,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, InvalidWrite, Loc, Merged, NotFound
from cadre.keys import NAMESPACE_EP
from cadre.logic.coded import check_unreferenced, differs, noun
from cadre.logic.distinct import forget_distinctions
from cadre.logic.operation import Operation
from cadre.model import Record, person_table, position_table, record_table, tenure_table
from cadre.shapes.common import ListSort, RecordRef, SortOrder


@dataclass(frozen=True)
class WriteTarget:
    """What a write addresses: the record in its path and the records it attaches.

    Without a `ref` the write creates a resource whose only record is its `ep`
    record.
    """

    ref: RecordRef | None
    same_as: Sequence[RecordRef] = ()

    @classmethod
    def of(
        cls, namespace: str | None, key: str | None, same_as: Sequence[RecordRef] = ()
    ) -> Self:
        """Build the target of a route, whose path may carry no record key."""
        if namespace is None or key is None:
            return cls(None, same_as)
        return cls(RecordRef(namespace=namespace, key=key), same_as)


class Saved[R](NamedTuple):
    """What a write left: the resource, and whether the write created it."""

    row: R
    created: bool


@dataclass(frozen=True, eq=False)
class End:
    """One end of a tenure: the resource it names, and the columns holding the record.

    An end is a record, not an id, so that a merge which moves the record carries the
    tenure along. No foreign key can see it; the queries that follow one are built
    here.
    """

    # The field of a tenure write that names this end.
    field: str
    resource: Table
    namespace: Column[str]
    key: Column[str]

    def names(self, records: Select[tuple[str, str]]) -> ColumnElement[bool]:
        """Match the tenures whose end is one of the selected (namespace, key) pairs."""
        return tuple_(self.namespace, self.key).in_(records)

    def held_by(self, resource_ids: Collection[int]) -> ColumnElement[bool]:
        """Match the tenures whose end names any record of the resources."""
        records = record_columns(self.resource.name).where(
            record_table.c.resource_id.in_(resource_ids)
        )
        return self.names(records)

    def join(self, records: FromClause) -> ColumnElement[bool]:
        """Join a tenure to the record its end names."""
        return (
            (records.c.resource == self.resource.name)
            & (records.c.namespace == self.namespace)
            & (records.c.key == self.key)
        )


PERSON_END = End(
    "person",
    person_table,
    tenure_table.c.person_namespace,
    tenure_table.c.person_key,
)
POSITION_END = End(
    "position",
    position_table,
    tenure_table.c.position_namespace,
    tenure_table.c.position_key,
)
ENDS = (PERSON_END, POSITION_END)
# The ends that name a resource by one of its records, by the resource they name. A
# delete is refused while one names a record of the resource, which would otherwise
# leave the reference dangling.
RECORD_REFERENCES: dict[str, list[End]] = {end.resource.name: [end] for end in ENDS}


async def get_record(
    conn: AsyncConnection, resource: str, namespace: str, key: str
) -> Record | None:
    stmt = select(record_table).where(
        record_table.c.resource == resource,
        record_table.c.namespace == namespace,
        record_table.c.key == key,
    )
    row = (await conn.execute(stmt)).one_or_none()
    return None if row is None else Record(**row._mapping)


async def attach_record(
    conn: AsyncConnection,
    resource: str,
    namespace: str,
    key: str,
    resource_id: int,
    loc: Loc | None = None,
) -> tuple[Record, bool]:
    """Attach a record to a resource, or bump `updated_at` if it is attached already.

    Returns the record and whether it was newly attached.

    A record attached to another resource of the same type is a conflict. Writes
    resolve and merge before attaching, so they never reach it; it guards direct
    callers.
    """
    record = await get_record(conn, resource, namespace, key)
    if record is None:
        insert_stmt = (
            insert(record_table)
            .values(
                resource=resource, namespace=namespace, key=key, resource_id=resource_id
            )
            .returning(record_table)
        )
        result = await conn.execute(insert_stmt)
    elif record.resource_id != resource_id:
        msg = f"Record {namespace}/{key} is attached to {resource} {record.resource_id}"
        raise Conflict(msg, loc=loc)
    else:
        update_stmt = (
            update(record_table)
            .where(
                record_table.c.resource == resource,
                record_table.c.namespace == namespace,
                record_table.c.key == key,
            )
            .values(updated_at=func.now())
            .returning(record_table)
        )
        result = await conn.execute(update_stmt)
    return Record(**result.one()._mapping), record is None


async def attach_own_record(
    conn: AsyncConnection, resource: str, resource_id: int
) -> None:
    """Give a newly created resource its `ep` record."""
    await attach_record(conn, resource, NAMESPACE_EP, str(resource_id), resource_id)


async def resolve_ref(
    conn: AsyncConnection, resource: str, ref: RecordRef, loc: Loc | None = None
) -> int:
    """Return the ID of the resource holding a record, or raise `NotFound`."""
    record = await get_record(conn, resource, ref.namespace, ref.key)
    if record is None:
        msg = f"No {resource} holds the record {ref.namespace}/{ref.key}"
        raise NotFound(msg, loc=loc)
    return record.resource_id


async def resolve_refs(
    conn: AsyncConnection,
    values: dict[str, Any],
    refs: dict[str, tuple[str, str]],
) -> None:
    """Replace each given reference field by the ID column it resolves to, in place.

    `refs` maps a field to the resource it refers to and the column it fills.
    """
    for field, (resource, column) in refs.items():
        if field in values:
            ref = values.pop(field)
            loc = ("body", field)
            values[column] = (
                None if ref is None else await resolve_ref(conn, resource, ref, loc)
            )


async def records_for(
    conn: AsyncConnection, resource: str, resource_ids: Sequence[int]
) -> dict[int, list[Record]]:
    """Return the records of several resources, keyed by resource ID."""
    records: dict[int, list[Record]] = defaultdict(list)
    if not resource_ids:
        return records
    stmt = (
        select(record_table)
        .where(
            record_table.c.resource == resource,
            record_table.c.resource_id.in_(resource_ids),
        )
        .order_by(record_table.c.namespace, record_table.c.key)
    )
    for row in await conn.execute(stmt):
        record = Record(**row._mapping)
        records[record.resource_id].append(record)
    return records


async def get_resource(
    conn: AsyncConnection, table: Table, resource_id: int
) -> RowMapping:
    stmt = select(table).where(table.c.id == resource_id)
    row = (await conn.execute(stmt)).one_or_none()
    if row is None:
        raise NotFound(f"No {noun(table)} with id {resource_id}")
    if row._mapping["merged_into_id"] is not None:
        raise Merged(table.name, row._mapping["merged_into_id"])
    return row._mapping


async def get_resources(
    conn: AsyncConnection, table: Table, ids: Sequence[int]
) -> dict[int, RowMapping]:
    """Read several resources in one query, refusing a missing or merged one.

    For a sweep that works through a batch of ids.
    """
    stmt = select(table).where(table.c.id.in_(ids))
    rows = {row.id: row._mapping for row in await conn.execute(stmt)}
    for resource_id in ids:
        row = rows.get(resource_id)
        if row is None:
            raise NotFound(f"No {noun(table)} with id {resource_id}")
        if row["merged_into_id"] is not None:
            raise Merged(table.name, row["merged_into_id"])
    return rows


async def get_resource_by_key(
    conn: AsyncConnection, table: Table, namespace: str, key: str
) -> RowMapping:
    record = await get_record(conn, table.name, namespace, key)
    if record is None:
        raise NotFound(f"No {noun(table)} holds the record {namespace}/{key}")
    return await get_resource(conn, table, record.resource_id)


async def page_resources(
    conn: AsyncConnection,
    table: Table,
    conditions: Sequence[ColumnElement[bool]],
    *,
    limit: int,
    offset: int,
    order: Sequence[ColumnElement[Any]] | None = None,
) -> tuple[list[RowMapping], int]:
    """Return one page of rows matching all conditions, and the total.

    Without an order the rows are in id order. Tombstones are never listed.
    """
    if "merged_into_id" in table.c:
        conditions = [*conditions, table.c.merged_into_id.is_(None)]
    count = select(func.count()).select_from(table).where(*conditions)
    total = await conn.scalar(count)
    stmt = (
        select(table)
        .where(*conditions)
        .order_by(*(order or [table.c.id]))
        .limit(limit)
        .offset(offset)
    )
    rows = [row._mapping for row in await conn.execute(stmt)]
    return rows, total or 0


def sort_order(
    table: Table, sort: ListSort | None, order: SortOrder = SortOrder.asc
) -> list[ColumnElement[Any]]:
    """Return the order-by clauses of a labelled resource's list read in the given sort.

    A missing label is last either way. Any sort falls back to label, A to Z, then
    id, since a job's bulk writes share one transaction's timestamp.
    """
    if sort is None:
        return [table.c.id]
    label = nulls_last(table.c.label.asc())
    if sort == ListSort.label:
        return [nulls_last(directed(table.c.label, order)), table.c.id]
    column = table.c.changed_at if sort == ListSort.changed else table.c.created_at
    return [directed(column, order), label, table.c.id]


def directed(column: ColumnElement[Any], order: SortOrder) -> UnaryExpression[Any]:
    """Order by a column in the given direction."""
    return column.desc() if order == SortOrder.desc else column.asc()


async def save_resource(
    conn: AsyncConnection,
    table: Table,
    existing_id: int | None,
    columns: dict[str, Any],
    target: WriteTarget,
) -> tuple[RowMapping, bool, bool]:
    """Insert or update a resource and attach the records of the write.

    Returns the row, whether it was created, and whether it was created or changed.
    `changed_at` moves when a column differs from what is stored or a record is newly
    attached; a repeated record is not a change.
    """
    resource = table.name
    differed = False
    if existing_id is None:
        stmt = insert(table).values(**columns).returning(table)
        row = (await conn.execute(stmt)).one()._mapping
        await attach_own_record(conn, resource, row["id"])
    else:
        existing = await get_resource(conn, table, existing_id)
        differed = differs(existing, columns)
        if differed:
            columns = {**columns, "changed_at": func.now()}
        row = await update_resource(conn, table, existing_id, columns)

    resource_id = row["id"]
    added = False
    if target.ref is not None:
        _, added = await attach_record(
            conn,
            resource,
            target.ref.namespace,
            target.ref.key,
            resource_id,
            loc=("path",),
        )
    for i, ref in enumerate(target.same_as):
        loc = ("body", "same_as", i)
        _, ref_added = await attach_record(
            conn, resource, ref.namespace, ref.key, resource_id, loc
        )
        added = added or ref_added
    if added and existing_id is not None and "changed_at" not in columns:
        changed_at = {"changed_at": func.now()}
        row = await update_resource(conn, table, existing_id, changed_at)
    created = existing_id is None
    return row, created, created or differed or added


async def update_resource(
    conn: AsyncConnection, table: Table, resource_id: int, columns: dict[str, Any]
) -> RowMapping:
    stmt = (
        update(table)
        .where(table.c.id == resource_id)
        .values(**columns)
        .returning(table)
    )
    row: RowMapping = (await conn.execute(stmt)).one()._mapping
    return row


def record_columns(resource: str) -> Select[tuple[str, str]]:
    """Select the (namespace, key) of every record of one resource type."""
    return select(record_table.c.namespace, record_table.c.key).where(
        record_table.c.resource == resource
    )


async def resolve_records(
    conn: AsyncConnection, resource: str, refs: Sequence[RecordRef]
) -> dict[RecordRef, int]:
    """Map each of the records to the ID of the resource holding it, in one query.

    A record no resource holds is left out.
    """
    if not refs:
        return {}
    pairs = {(ref.namespace, ref.key) for ref in refs}
    stmt = select(
        record_table.c.namespace, record_table.c.key, record_table.c.resource_id
    ).where(
        record_table.c.resource == resource,
        tuple_(record_table.c.namespace, record_table.c.key).in_(pairs),
    )
    return {
        RecordRef(namespace=r.namespace, key=r.key): r.resource_id
        for r in await conn.execute(stmt)
    }


async def check_unnamed(conn: AsyncConnection, table: Table, resource_id: int) -> None:
    """Raise `InvalidWrite` while a record reference names one of a resource's records.

    The record-reference counterpart of `check_unreferenced`, for the columns listed in
    `RECORD_REFERENCES`, which no foreign key covers.
    """
    own_records = record_columns(table.name).where(
        record_table.c.resource_id == resource_id
    )
    for end in RECORD_REFERENCES.get(table.name, []):
        stmt = select(end.namespace).where(end.names(own_records)).limit(1)
        if await conn.scalar(stmt) is not None:
            name = f"{end.namespace.table.name}.{end.namespace.name}/{end.key.name}"
            msg = f"{noun(table).capitalize()} {resource_id!r} is named by {name}"
            raise InvalidWrite(msg)


async def delete_resource(
    conn: AsyncConnection, table: Table, resource_id: int, op: Operation
) -> None:
    """Delete a resource and its records, unless a row anywhere still refers to it.

    The records go with the resource, so their keys are free to create a new one.
    """
    await get_resource(conn, table, resource_id)
    await check_unreferenced(conn, table, resource_id)
    await check_unnamed(conn, table, resource_id)
    await forget_distinctions(conn, table.name, resource_id)
    await conn.execute(
        delete(record_table).where(
            record_table.c.resource == table.name,
            record_table.c.resource_id == resource_id,
        )
    )
    await conn.execute(delete(table).where(table.c.id == resource_id))
    op.touch(table.name, resource_id)


async def mark_changed(
    conn: AsyncConnection, table: Table, resource_ids: Sequence[int]
) -> None:
    """Move `changed_at` on resources whose links or pages changed."""
    stmt = (
        update(table).where(table.c.id.in_(resource_ids)).values(changed_at=func.now())
    )
    await conn.execute(stmt)
