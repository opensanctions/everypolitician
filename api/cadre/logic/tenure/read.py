"""Reading tenures, what their ends resolve to, and the dates they are read against."""

from collections.abc import Sequence
from itertools import combinations
from typing import Any, NamedTuple

from sqlalchemy import ColumnElement, func, nulls_last, select, tuple_
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict
from cadre.logic import dates
from cadre.logic.fact import facts_of
from cadre.logic.record import (
    PERSON_END,
    POSITION_END,
    End,
    directed,
    record_columns,
    records_for,
    resolve_records,
)
from cadre.logic.resource import Resource
from cadre.logic.tenure.rules import TenureContext, compatible_tenures
from cadre.logic.term import position_calendars
from cadre.model import (
    PersonStatus,
    Status,
    Tenure,
    TenureStatus,
    body_table,
    person_table,
    position_table,
    record_table,
    tenure_table,
    territory_table,
)
from cadre.shapes.common import RecordRef, SortOrder
from cadre.shapes.tenure import TenureDetail, TenureRead, TenureSort

RESOURCE = tenure_table.name


class TenureEnds(NamedTuple):
    """The person and the position a tenure's ends resolve to.

    An end whose record no resource holds is None.
    """

    person_id: int | None
    position_id: int | None


async def check_merge(conn: AsyncConnection, ids: Sequence[int]) -> None:
    """Refuse to merge tenures of different ends, or with contradicting dates."""
    stmt = select(tenure_table).where(tenure_table.c.id.in_(ids))
    tenures = [Tenure(**row._mapping) for row in await conn.execute(stmt)]
    ends = await resolve_ends(conn, tenures)
    if len(set(ends.values())) > 1:
        raise Conflict("The tenures name different persons or positions")
    for a, b in combinations(tenures, 2):
        if not compatible_tenures(a, b):
            msg = f"Tenure {a.id} and tenure {b.id} have contradicting dates"
            raise Conflict(msg)


TENURES = Resource(
    tenure_table,
    Tenure,
    check_before=check_merge,
    blanks={"status": TenureStatus.unknown.value},
)


async def get_tenure(conn: AsyncConnection, tenure_id: int) -> Tenure:
    return await TENURES.get(conn, tenure_id)


async def get_tenure_by_key(conn: AsyncConnection, namespace: str, key: str) -> Tenure:
    return await TENURES.get_by_key(conn, namespace, key)


async def list_tenures(
    conn: AsyncConnection,
    limit: int,
    offset: int,
    *,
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
    for ids, end in [(persons, PERSON_END), (positions, POSITION_END)]:
        if ids:
            conditions.append(end.held_by(ids))
    if statuses:
        conditions.append(table.c.status.in_([s.value for s in statuses]))
    if person_statuses:
        records = (
            record_columns(person_table.name)
            .join(person_table, person_table.c.id == record_table.c.resource_id)
            .where(person_table.c.status.in_([s.value for s in person_statuses]))
        )
        conditions.append(PERSON_END.names(records))
    clauses = None if sort is None else tenure_order(sort, order)
    return await TENURES.page(
        conn, conditions, limit=limit, offset=offset, order=clauses
    )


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
        TenureSort.person: end_label(PERSON_END),
        TenureSort.position: end_label(POSITION_END),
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


def end_label(end: End) -> ColumnElement[Any]:
    """Select the label of the resource at one end of each tenure, for ordering."""
    resource = end.resource
    return (
        select(resource.c.label)
        .select_from(record_table)
        .join(resource, resource.c.id == record_table.c.resource_id)
        .where(end.join(record_table))
        .scalar_subquery()
    )


async def holders_of(conn: AsyncConnection, tenure_id: int) -> set[int]:
    """Return the id of the person a tenure names, as a set of none or one."""
    tenure = await get_tenure(conn, tenure_id)
    person_id = (await resolve_ends(conn, [tenure]))[tenure.id].person_id
    return set() if person_id is None else {person_id}


_persons = record_table.alias("person_record")
_positions = record_table.alias("position_record")
_pair = (
    _persons.c.resource_id.label("holder_id"),
    _positions.c.resource_id.label("office_id"),
)
_live_pairs = (
    select(*_pair)
    .select_from(tenure_table)
    .join(_persons, PERSON_END.join(_persons))
    .join(_positions, POSITION_END.join(_positions))
    .where(tenure_table.c.merged_into_id.is_(None))
)


async def pairs_with_several_tenures(conn: AsyncConnection) -> list[TenureEnds]:
    """List the resolved pairs that more than one live tenure names."""
    stmt = _live_pairs.group_by(*_pair).having(func.count() > 1).order_by(*_pair)
    return [
        TenureEnds(row.holder_id, row.office_id) for row in await conn.execute(stmt)
    ]


async def tenure_groups(
    conn: AsyncConnection, pairs: Sequence[TenureEnds]
) -> dict[TenureEnds, list[Tenure]]:
    stmt = (
        _live_pairs.add_columns(tenure_table)
        .where(tuple_(*_pair).in_(pairs))
        .order_by(*_pair, tenure_table.c.id)
    )
    groups: dict[TenureEnds, list[Tenure]] = {}
    for row in await conn.execute(stmt):
        ends = TenureEnds(row.holder_id, row.office_id)
        groups.setdefault(ends, []).append(Tenure(**row._mapping))
    return groups


def held_by_person(person_id: int) -> ColumnElement[bool]:
    """Match the live tenures whose person end names any record of the person."""
    return tenure_table.c.merged_into_id.is_(None) & PERSON_END.held_by([person_id])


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
        .join(record_table, PERSON_END.join(record_table))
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
    conditions = [
        table.c.merged_into_id.is_(None),
        PERSON_END.held_by([person_id]),
        POSITION_END.held_by([position_id]),
    ]
    stmt = select(table).where(*conditions).order_by(table.c.id)
    return [Tenure(**row._mapping) for row in await conn.execute(stmt)]


async def tenure_contexts(
    conn: AsyncConnection, tenures: Sequence[Tenure]
) -> dict[int, TenureContext]:
    """Map each tenure to its holder's death, its position's dissolution and calendar.

    Both ends are resolved once per batch, including any moves from merges.
    """
    ends = await resolve_ends(conn, tenures)
    persons = {e.person_id for e in ends.values() if e.person_id is not None}
    positions = {e.position_id for e in ends.values() if e.position_id is not None}
    deaths = await death_dates_of(conn, sorted(persons))
    dissolutions = await dissolutions_of(conn, sorted(positions))
    calendars = await position_calendars(conn, sorted(positions))
    return {
        tid: TenureContext(
            died=deaths.get(person) if person is not None else None,
            dissolved=dissolutions[position].date if position is not None else None,
            territory_gone=position is not None
            and dissolutions[position].territory_gone,
            calendar=calendars.get(position, {}) if position is not None else {},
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


class Dissolution(NamedTuple):
    """What ends the tenures of a position whatever their own dates say."""

    # The earliest date the position, its own body or its own territory ceased.
    date: str | None = None
    # Whether its territory was dissolved on a date nobody knows.
    territory_gone: bool = False


async def dissolutions_of(
    conn: AsyncConnection, position_ids: Sequence[int]
) -> dict[int, Dissolution]:
    """Map each position's id to its dissolution; every id asked for is there.

    A body or a territory above the position's own contributes nothing.
    """
    stmt = (
        select(
            position_table.c.id,
            position_table.c.dissolution_date,
            body_table.c.dissolution_date.label("body_date"),
            territory_table.c.dissolution_date.label("territory_date"),
            territory_table.c.status.label("territory_status"),
        )
        .select_from(position_table)
        .join(territory_table, position_table.c.territory_id == territory_table.c.id)
        .outerjoin(body_table, position_table.c.body_id == body_table.c.id)
        .where(position_table.c.id.in_(position_ids))
    )
    found = {
        row.id: Dissolution(
            dates.earliest(
                d
                for d in (row.dissolution_date, row.body_date, row.territory_date)
                if d
            ),
            row.territory_status == Status.dissolved and row.territory_date is None,
        )
        for row in await conn.execute(stmt)
    }
    return {pid: found.get(pid, Dissolution()) for pid in position_ids}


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
) -> dict[int, TenureEnds]:
    """Map each tenure's id to the person and position its ends resolve to.

    Two queries for any number of tenures.
    """
    persons = {
        t.id: RecordRef(namespace=t.person_namespace, key=t.person_key) for t in tenures
    }
    positions = {
        t.id: RecordRef(namespace=t.position_namespace, key=t.position_key)
        for t in tenures
    }
    holders = await resolve_records(conn, person_table.name, list(persons.values()))
    held = await resolve_records(conn, position_table.name, list(positions.values()))
    return {
        t.id: TenureEnds(holders.get(persons[t.id]), held.get(positions[t.id]))
        for t in tenures
    }
