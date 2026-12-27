"""Reading tenures, what their ends resolve to, and the dates they are read against."""

from collections.abc import Callable, Sequence
from typing import Any

from sqlalchemy import (
    ColumnElement,
    FromClause,
    Table,
    func,
    nulls_last,
    select,
    tuple_,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic import dates
from cadre.logic.fact import facts_of
from cadre.logic.record import (
    directed,
    get_resource,
    get_resource_by_key,
    page_resources,
    person_record_join,
    position_record_join,
    record_columns,
    records_for,
    resolve_records,
)
from cadre.logic.term import position_calendars
from cadre.model import (
    PersonStatus,
    Tenure,
    TenureStatus,
    body_table,
    person_table,
    position_table,
    record_table,
    tenure_table,
)
from cadre.shapes.common import RecordRef, SortOrder
from cadre.shapes.tenure import TenureDetail, TenureRead, TenureSort

RESOURCE = tenure_table.name
# Each end: the field of the write, the resource it names, and its stored columns.
ENDS = {
    "person": (person_table.name, "person_namespace", "person_key"),
    "position": (position_table.name, "position_namespace", "position_key"),
}


async def get_tenure(conn: AsyncConnection, tenure_id: int) -> Tenure:
    return Tenure(**await get_resource(conn, tenure_table, tenure_id))


async def get_tenure_by_key(conn: AsyncConnection, namespace: str, key: str) -> Tenure:
    return Tenure(**await get_resource_by_key(conn, tenure_table, namespace, key))


async def list_tenures(
    conn: AsyncConnection,
    limit: int,
    offset: int,
    persons: list[int] | None = None,
    positions: list[int] | None = None,
    statuses: list[TenureStatus] | None = None,
    person_statuses: list[PersonStatus] | None = None,
    sort: TenureSort | None = None,
    order: SortOrder = SortOrder.asc,
) -> tuple[list[Tenure], int]:
    """List tenures, optionally filtered by person, position, status and the status
    of the person holding them.

    A person or position filter matches the tenures whose end names any record of the
    resource. Several values of one filter widen the match; different filters narrow
    it.
    """
    table = tenure_table
    conditions: list[ColumnElement[bool]] = []
    for ids, (resource, namespace, key) in [
        (persons, ENDS["person"]),
        (positions, ENDS["position"]),
    ]:
        if ids:
            records = record_columns(resource).where(
                record_table.c.resource_id.in_(ids)
            )
            conditions.append(tuple_(table.c[namespace], table.c[key]).in_(records))
    if statuses:
        conditions.append(table.c.status.in_([s.value for s in statuses]))
    if person_statuses:
        resource, namespace, key = ENDS["person"]
        records = (
            record_columns(resource)
            .join(person_table, person_table.c.id == record_table.c.resource_id)
            .where(person_table.c.status.in_([s.value for s in person_statuses]))
        )
        conditions.append(tuple_(table.c[namespace], table.c[key]).in_(records))
    clauses = None if sort is None else tenure_order(sort, order)
    rows, total = await page_resources(conn, table, conditions, limit, offset, clauses)
    return [Tenure(**row) for row in rows], total


def tenure_order(
    sort: TenureSort, order: SortOrder = SortOrder.asc
) -> list[ColumnElement[Any]]:
    """Return the order-by clauses of a tenure list read in the given sort.

    Dates are the tenure's own, else its term's, as the admin shows them; partial ISO
    dates sort as text. An undated start and a missing label are last either way; an
    open end is the latest, which is where Postgres puts nulls by default. Any sort
    falls back to start, newest first, then the person's label, then the position's,
    then id.
    """
    table = tenure_table
    columns = {
        TenureSort.start: func.coalesce(table.c.start_date, table.c.term_start),
        TenureSort.end: func.coalesce(table.c.end_date, table.c.term_end),
        TenureSort.person: end_label(person_table, person_record_join),
        TenureSort.position: end_label(position_table, position_record_join),
    }

    def key(s: TenureSort, direction: SortOrder) -> ColumnElement[Any]:
        clause = directed(columns[s], direction)
        return clause if s == TenureSort.end else nulls_last(clause)

    fallback = [
        (TenureSort.start, SortOrder.desc),
        (TenureSort.person, SortOrder.asc),
        (TenureSort.position, SortOrder.asc),
    ]
    ties = [key(s, direction) for s, direction in fallback if s != sort]
    return [key(sort, order), *ties, table.c.id]


def end_label(
    resource: Table, joined: Callable[[FromClause], ColumnElement[bool]]
) -> ColumnElement[Any]:
    """Select the label of the resource at one end of each tenure, for ordering."""
    return (
        select(resource.c.label)
        .select_from(record_table)
        .join(resource, resource.c.id == record_table.c.resource_id)
        .where(joined(record_table))
        .scalar_subquery()
    )


async def holders_of(conn: AsyncConnection, tenure_id: int) -> set[int]:
    """Return the id of the person a tenure names, as a set of none or one."""
    tenure = await get_tenure(conn, tenure_id)
    person_id, _ = (await resolve_ends(conn, [tenure]))[tenure.id]
    return set() if person_id is None else {person_id}


async def pairs_with_several_tenures(conn: AsyncConnection) -> list[tuple[int, int]]:
    """List the (person id, position id) pairs that more than one live tenure names."""
    table = tenure_table
    persons = record_table.alias("person_record")
    positions = record_table.alias("position_record")
    stmt = (
        select(persons.c.resource_id, positions.c.resource_id)
        .select_from(table)
        .join(persons, person_record_join(persons))
        .join(positions, position_record_join(positions))
        .where(table.c.merged_into_id.is_(None))
        .group_by(persons.c.resource_id, positions.c.resource_id)
        .having(func.count() > 1)
        .order_by(persons.c.resource_id, positions.c.resource_id)
    )
    return [(row[0], row[1]) for row in await conn.execute(stmt)]


def held_by_person(person_id: int) -> ColumnElement[bool]:
    """Match the live tenures whose person end names any record of the person."""
    table = tenure_table
    resource, namespace, key = ENDS["person"]
    records = record_columns(resource).where(record_table.c.resource_id == person_id)
    return table.c.merged_into_id.is_(None) & tuple_(
        table.c[namespace], table.c[key]
    ).in_(records)


async def live_tenure_ids_of_person(conn: AsyncConnection, person_id: int) -> list[int]:
    """List the ids of the live tenures whose person end names any record of the person."""
    stmt = (
        select(tenure_table.c.id)
        .where(held_by_person(person_id))
        .order_by(tenure_table.c.id)
    )
    return list((await conn.scalars(stmt)).all())


async def live_tenures_of_person(conn: AsyncConnection, person_id: int) -> list[Tenure]:
    """List the live tenures whose person end names any record of the person."""
    stmt = (
        select(tenure_table)
        .where(held_by_person(person_id))
        .order_by(tenure_table.c.id)
    )
    return [Tenure(**row._mapping) for row in await conn.execute(stmt)]


async def live_tenures_of_persons(
    conn: AsyncConnection, person_ids: Sequence[int]
) -> dict[int, list[Tenure]]:
    """Map each person to their live tenures, in one query for a batch of persons."""
    if not person_ids:
        return {}
    table = tenure_table
    stmt = (
        select(table, record_table.c.resource_id.label("holder_id"))
        .join(record_table, person_record_join(record_table))
        .where(
            table.c.merged_into_id.is_(None),
            record_table.c.resource_id.in_(person_ids),
        )
        .order_by(table.c.id)
    )
    held: dict[int, list[Tenure]] = {}
    for row in await conn.execute(stmt):
        values = dict(row._mapping)
        held.setdefault(values.pop("holder_id"), []).append(Tenure(**values))
    return held


async def live_tenures_of_pair(
    conn: AsyncConnection, person_id: int, position_id: int
) -> list[Tenure]:
    """List the live tenures whose ends name any record of the person and the position."""
    table = tenure_table
    conditions: list[ColumnElement[bool]] = [table.c.merged_into_id.is_(None)]
    for resource_id, (resource, namespace, key) in [
        (person_id, ENDS["person"]),
        (position_id, ENDS["position"]),
    ]:
        records = record_columns(resource).where(
            record_table.c.resource_id == resource_id
        )
        conditions.append(tuple_(table.c[namespace], table.c[key]).in_(records))
    stmt = select(table).where(*conditions).order_by(table.c.id)
    return [Tenure(**row._mapping) for row in await conn.execute(stmt)]


async def tenure_date_inputs(
    conn: AsyncConnection, tenures: Sequence[Tenure]
) -> dict[int, tuple[str | None, str | None, dict[str, str]]]:
    """Map each tenure to its holder's death, its position's dissolution and calendar.

    Both ends are resolved once per batch, including any moves from merges.
    """
    ends = await resolve_ends(conn, tenures)
    persons = {person for person, _ in ends.values() if person is not None}
    positions = {position for _, position in ends.values() if position is not None}
    deaths = await death_dates_of(conn, sorted(persons))
    dissolutions = await dissolution_dates_of(conn, sorted(positions))
    calendars = await position_calendars(conn, sorted(positions))
    return {
        tid: (
            deaths.get(person) if person is not None else None,
            dissolutions.get(position) if position is not None else None,
            calendars.get(position, {}) if position is not None else {},
        )
        for tid, (person, position) in ends.items()
    }


async def death_dates_of(
    conn: AsyncConnection, person_ids: Sequence[int]
) -> dict[int, str | None]:
    """Map each person's id to their picked death date; every id asked for is there."""
    stmt = select(person_table.c.id, person_table.c.death_date).where(
        person_table.c.id.in_(person_ids)
    )
    deaths = {row.id: row.death_date for row in await conn.execute(stmt)}
    return {person_id: deaths.get(person_id) for person_id in person_ids}


async def dissolution_dates_of(
    conn: AsyncConnection, position_ids: Sequence[int]
) -> dict[int, str | None]:
    """Map each position's id to the date it or its own body was dissolved.

    The earlier of the two picked dates; every id asked for is there. A body above
    the position's own contributes nothing.
    """
    stmt = (
        select(
            position_table.c.id,
            position_table.c.dissolution_date,
            body_table.c.dissolution_date.label("body_dissolution_date"),
        )
        .select_from(position_table)
        .outerjoin(body_table, position_table.c.body_id == body_table.c.id)
        .where(position_table.c.id.in_(position_ids))
    )
    found = {
        row.id: dates.earliest(
            d for d in (row.dissolution_date, row.body_dissolution_date) if d
        )
        for row in await conn.execute(stmt)
    }
    return {position_id: found.get(position_id) for position_id in position_ids}


async def read_tenures(
    conn: AsyncConnection, tenures: list[Tenure]
) -> list[TenureRead]:
    """Build read shapes for several tenures, resolving their ends in two queries."""
    records = await records_for(conn, RESOURCE, [t.id for t in tenures])
    ends = await resolve_ends(conn, tenures)
    return [TenureRead.of(t, records[t.id], *ends[t.id]) for t in tenures]


async def read_tenure(conn: AsyncConnection, tenure: Tenure) -> TenureDetail:
    """Build the read shape of one tenure, with its live facts."""
    read = (await read_tenures(conn, [tenure]))[0]
    facts = await facts_of(conn, RESOURCE, tenure.id)
    return TenureDetail(**read.model_dump(), facts=facts)


async def resolve_ends(
    conn: AsyncConnection, tenures: Sequence[Tenure]
) -> dict[int, tuple[int | None, int | None]]:
    """Map each tenure's id to the person and position its ends resolve to.

    Two queries for any number of tenures. An end whose record no resource holds
    resolves to None.
    """
    persons = await resolve_records(
        conn,
        person_table.name,
        [RecordRef(namespace=t.person_namespace, key=t.person_key) for t in tenures],
    )
    positions = await resolve_records(
        conn,
        position_table.name,
        [
            RecordRef(namespace=t.position_namespace, key=t.position_key)
            for t in tenures
        ],
    )
    return {
        t.id: (
            persons.get((t.person_namespace, t.person_key)),
            positions.get((t.position_namespace, t.position_key)),
        )
        for t in tenures
    }
