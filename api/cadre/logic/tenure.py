"""Tenures: reading, writing, merging and deleting them by record key.

A tenure names its person and position by records, resolved through the record table
on every read, so a merge that moves the records moves the tenure with no update.
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from functools import partial
from itertools import combinations
from typing import Any

from rigour.dates import ended_before, prefix_interval, starts_after
from rigour.langs import LangStr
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

from cadre.exc import Conflict
from cadre.logic import dates
from cadre.logic.coded import differs
from cadre.logic.fact import facts_of, repick, save_with_facts
from cadre.logic.merge import merge_by_refs, merge_resources, resolve_target
from cadre.logic.operation import Operation
from cadre.logic.reconcile import index_person
from cadre.logic.record import (
    delete_resource,
    directed,
    get_resource,
    get_resource_by_key,
    page_resources,
    person_record_join,
    position_record_join,
    record_columns,
    records_for,
    resolve_records,
    resolve_ref,
    update_resource,
)
from cadre.logic.term import position_calendars
from cadre.logs import get_logger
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
from cadre.shapes.tenure import TenureDetail, TenureRead, TenureSort, TenureWrite

log = get_logger(__name__)

RESOURCE = tenure_table.name
# Each end: the field of the write, the resource it names, and its stored columns.
ENDS = {
    "person": (person_table.name, "person_namespace", "person_key"),
    "position": (position_table.name, "position_namespace", "position_key"),
}
# The dates two tenures must agree on to describe one term.
DATED = ("start_date", "end_date", "term_start", "term_end")
# The columns that date a term's start, and its end: one source's start date agrees
# with another's term start.
STARTS = ("start_date", "term_start")
ENDS_OF_TERM = ("end_date", "term_end")
# Each date column, the Occupancy property it is picked from, and whether the earliest
# or the latest of the most precise values wins.
DATE_FACTS = {
    "start_date": ("startDate", dates.earliest),
    "term_start": ("periodStart", dates.earliest),
    "end_date": ("endDate", dates.latest),
    "term_end": ("periodEnd", dates.latest),
    "declaration_date": ("declarationDate", dates.latest),
}
# How many tenures the status sweep reads and commits at once.
SWEEP_BATCH = 100


def compatible_tenures(a: Tenure, b: Tenure) -> bool:
    """Tell whether two tenures can describe the same term, by their dates.

    Each date is compared with the same date of the other tenure only; the
    declaration date, a day the office was held, never contradicts.
    """
    return all(dates.compatible(getattr(a, n), getattr(b, n)) for n in DATED)


def same_term(a: Tenure, b: Tenure) -> bool:
    """Tell whether two tenures of one pair are one term, strictly enough to fold unasked.

    No same-named date may contradict. The starts or the ends agree at month
    precision on both sides, since nobody starts or leaves one job twice in a month,
    and the other pair agrees too or is missing on one side. A tenure without dates
    is never anyone's term. Explicit merges only need `compatible_tenures`.
    """
    if not compatible_tenures(a, b):
        return False
    starts_agree = agree_at_month(a, b, STARTS)
    ends_agree = agree_at_month(a, b, ENDS_OF_TERM)
    starts_settled = starts_agree or undated_on_a_side(a, b, STARTS)
    ends_settled = ends_agree or undated_on_a_side(a, b, ENDS_OF_TERM)
    return (starts_agree or ends_agree) and starts_settled and ends_settled


def agree_at_month(a: Tenure, b: Tenure, columns: Sequence[str]) -> bool:
    """Tell whether any of the columns on one tenure names the month of any on the other."""
    return any(
        dates.same_month(getattr(a, x), getattr(b, y)) for x in columns for y in columns
    )


def undated_on_a_side(a: Tenure, b: Tenure, columns: Sequence[str]) -> bool:
    """Tell whether one of the tenures has none of the columns."""
    return any(all(getattr(t, c) is None for c in columns) for t in (a, b))


def sole_term_match(tenure: Tenure, group: Sequence[Tenure]) -> Tenure | None:
    """Return the one other tenure of the group that is the tenure's term, if exactly one."""
    matches = [t for t in group if t.id != tenure.id and same_term(tenure, t)]
    return matches[0] if len(matches) == 1 else None


def mutual_term_match(tenure: Tenure, group: Sequence[Tenure]) -> Tenure | None:
    """Return the tenure's sole term match in the group, if the tenure is its sole match too.

    The rule is not transitive, so a tenure that matches two others which contradict
    each other is ambiguous, and stays for a human or a job; only a match that is
    unambiguous from both sides folds.
    """
    match = sole_term_match(tenure, group)
    if match is None:
        return None
    back = sole_term_match(match, group)
    return match if back is not None and back.id == tenure.id else None


def foldable_pair(group: Sequence[Tenure]) -> tuple[Tenure, Tenure] | None:
    """Find the first tenure, by id, that has a mutual term match, and that match."""
    for a in group:
        b = mutual_term_match(a, group)
        if b is not None:
            return a, b
    return None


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


async def write_tenure(
    conn: AsyncConnection,
    namespace: str | None,
    key: str | None,
    data: TenureWrite,
    op: Operation,
) -> tuple[Tenure, bool]:
    """Create or update the tenure holding a record; returns it and whether created.

    Without a key, it creates one whose only record is its `ep` record.

    Each end given must name a record of an existing person or position. The
    persons the tenure names before and after the write are reindexed, since the
    tenure is what links them to their positions.
    """
    existing_id, _ = await resolve_target(
        conn, tenure_table, namespace, key, data.same_as, op, check_before=check_merge
    )
    holders: set[int] = set()
    person_id = position_id = None
    if existing_id is not None:
        stored = await get_tenure(conn, existing_id)
        person_id, position_id = (await resolve_ends(conn, [stored]))[existing_id]
        if person_id is not None:
            holders.add(person_id)
    columns = data.given(creating=existing_id is None)
    resolved = await store_ends(conn, columns)
    person_id = resolved.get("person", person_id)
    position_id = resolved.get("position", position_id)
    died = dissolved = None
    if person_id is not None:
        died = (await death_dates_of(conn, [person_id]))[person_id]
    calendar: dict[str, str] = {}
    if position_id is not None:
        dissolved = (await dissolution_dates_of(conn, [position_id]))[position_id]
        calendar = (await position_calendars(conn, [position_id])).get(position_id, {})
    row, created = await save_with_facts(
        conn,
        tenure_table,
        existing_id,
        columns,
        namespace,
        key,
        data.same_as,
        data.facts,
        op,
        pick=partial(
            pick_tenure_columns, died=died, dissolved=dissolved, calendar=calendar
        ),
    )
    tenure = Tenure(**row)
    if created:
        folded = await fold_tenure(conn, tenure, op)
        if folded is not None:
            tenure, created = folded, False
    holders.update(await holders_of(conn, tenure.id))
    for holder in sorted(holders):
        await index_person(conn, holder)
    return tenure, created


async def holders_of(conn: AsyncConnection, tenure_id: int) -> set[int]:
    """Return the id of the person a tenure names, as a set of none or one."""
    tenure = await get_tenure(conn, tenure_id)
    person_id, _ = (await resolve_ends(conn, [tenure]))[tenure.id]
    return set() if person_id is None else {person_id}


async def fold_tenure(
    conn: AsyncConnection, tenure: Tenure, op: Operation
) -> Tenure | None:
    """Attach a newly written tenure to the one live tenure of its pair it is a term of.

    Returns the survivor, or None when the tenure stays its own: no other tenure of
    the pair is its term under `same_term`, or the match is ambiguous.
    """
    person_id, position_id = (await resolve_ends(conn, [tenure]))[tenure.id]
    if person_id is None or position_id is None:
        return None
    group = await live_tenures_of_pair(conn, person_id, position_id)
    match = mutual_term_match(tenure, group)
    if match is None:
        return None
    survivor = await fold_pair(conn, match, tenure, op)
    return await get_tenure(conn, survivor)


async def fold_pair(
    conn: AsyncConnection, a: Tenure, b: Tenure, op: Operation | None
) -> int:
    """Merge two tenures the strict rule says are one term; returns the survivor's id."""
    survivor = await merge_resources(conn, tenure_table, [a.id, b.id], op)
    await repick_tenures(conn, [survivor])
    log.info("Folded tenures", survivor=survivor, loser=max(a.id, b.id))
    return survivor


async def fold_duplicate_tenures(conn: AsyncConnection) -> int:
    """Fold the live tenures of each pair the strict rule says are one term.

    For `cadre reprocess`: a person or position merge brings the tenures of two
    sources onto one pair, and nothing re-examines them until here. Commits after
    each pair. Returns how many tenures were folded away.
    """
    folded = 0
    for person_id, position_id in await pairs_with_several_tenures(conn):
        group = await live_tenures_of_pair(conn, person_id, position_id)
        while (pair := foldable_pair(group)) is not None:
            await fold_pair(conn, *pair, None)
            folded += 1
            group = await live_tenures_of_pair(conn, person_id, position_id)
        await conn.commit()
    return folded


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


def pick_tenure_columns(
    facts: Mapping[str, Sequence[LangStr]],
    columns: Mapping[str, Any],
    died: str | None,
    dissolved: str | None,
    calendar: Mapping[str, str],
) -> dict[str, Any]:
    """Pick a tenure's date columns from its date facts, then `ended_on` and status.

    Dates are always picked, so a date with no fact is null. `died` is the holder's
    death date, `dissolved` the date the position or its own body was dissolved.
    The calendar contributes only to `ended_on`, never to folding.
    """
    picked: dict[str, Any] = {
        column: choose(facts.get(prop, []))
        for column, (prop, choose) in DATE_FACTS.items()
    }
    now = datetime.now(UTC)
    picked["ended_on"] = tenure_ended_on(picked, now, died, calendar, dissolved)
    stored = TenureStatus(columns.get("status") or TenureStatus.unknown)
    status = tenure_status_from_dates(picked, stored, now, died, dissolved)
    picked["status"] = status.value
    return picked


def tenure_ended_on(
    picked: Mapping[str, Any],
    now: datetime,
    died: str | None,
    calendar: Mapping[str, str] | None = None,
    dissolved: str | None = None,
) -> str | None:
    """Derive the date a tenure counts as over from without changing the tenure's dates or status.

    Only an undated end can use the legislative calendar. A later declaration
    shows the holder was still in office. The holder's death and the dissolution
    of the position or its body can shorten any of these ends.
    """
    candidate = picked["end_date"] or picked["term_end"]
    if candidate is None:
        candidate = picked["declaration_date"]
        start = picked.get("term_start") or picked.get("start_date")
        inferred = calendar.get(start[:7]) if calendar and start else None
        # A declaration within a partially dated term end cannot refine it.
        if inferred is not None and (
            candidate is None
            or prefix_interval(candidate).start < prefix_interval(inferred).end
        ):
            candidate = inferred
    cuts = [d for d in (candidate, died, dissolved) if d is not None]
    candidate = dates.earliest(cuts)
    if candidate is None or not ended_before(candidate, now):
        return None
    return str(candidate)


def tenure_status_from_dates(
    picked: Mapping[str, Any],
    stored: TenureStatus,
    now: datetime,
    died: str | None,
    dissolved: str | None = None,
) -> TenureStatus:
    """Derive whether a tenure is current or ended from its dates, else keep `stored`.

    The dates only ever say current or ended, so a status a job set is never
    overwritten with unknown. A term that runs on says nothing about the member, who
    may have left early. A holder's past death, or a past dissolution of the position
    or its body, ends the tenure whatever its dates say; either date still to come is
    ignored.
    """
    start, end, term_end = picked["start_date"], picked["end_date"], picked["term_end"]
    derived = TenureStatus.unknown
    if any(d is not None and ended_before(d, now) for d in (died, dissolved)):
        derived = TenureStatus.ended
    elif start is not None and starts_after(start, now):
        derived = TenureStatus.unknown
    elif end is not None:
        ended = ended_before(end, now)
        derived = TenureStatus.ended if ended else TenureStatus.current
    elif term_end is not None and ended_before(term_end, now):
        derived = TenureStatus.ended
    return stored if derived == TenureStatus.unknown else derived


async def store_ends(conn: AsyncConnection, columns: dict[str, Any]) -> dict[str, int]:
    """Replace each given end by its namespace and key columns, in place.

    Return the resolved ids of the ends the write names.
    """
    resolved: dict[str, int] = {}
    for field, (resource, namespace, key) in ENDS.items():
        if field in columns:
            ref: RecordRef = columns.pop(field)
            resolved[field] = await resolve_ref(conn, resource, ref, ("body", field))
            columns[namespace] = ref.namespace
            columns[key] = ref.key
    return resolved


async def delete_tenure(conn: AsyncConnection, tenure_id: int, op: Operation) -> None:
    """Delete a tenure and reindex the person it linked to a position."""
    holders = await holders_of(conn, tenure_id)
    await delete_resource(conn, tenure_table, tenure_id, op)
    for holder in sorted(holders):
        await index_person(conn, holder)


async def merge_tenures(
    conn: AsyncConnection, refs: Sequence[RecordRef], op: Operation
) -> Tenure:
    """Merge the tenures holding the records into one; returns the survivor."""
    survivor = await merge_by_refs(
        conn, tenure_table, refs, op, check_before=check_merge
    )
    await repick_tenures(conn, [survivor])
    return Tenure(**await get_resource(conn, tenure_table, survivor))


async def repick_tenures(conn: AsyncConnection, ids: Sequence[int]) -> None:
    """Recompute the picked columns of tenures whose facts changed outside a write."""
    stmt = select(tenure_table).where(tenure_table.c.id.in_(ids))
    tenures = [Tenure(**row._mapping) for row in await conn.execute(stmt)]
    inputs = await tenure_date_inputs(conn, tenures)
    for tenure in tenures:
        died, dissolved, calendar = inputs[tenure.id]
        pick = partial(
            pick_tenure_columns, died=died, dissolved=dissolved, calendar=calendar
        )
        await repick(conn, tenure_table, [tenure.id], pick)


async def repick_tenures_of_positions(
    conn: AsyncConnection, position_ids: Sequence[int]
) -> None:
    """Recompute the picked columns of the live tenures in the positions.

    For a position whose dissolution date moved, since the `ended_on` and status
    of its tenures follow it.
    """
    resource, namespace, key = ENDS["position"]
    records = record_columns(resource).where(
        record_table.c.resource_id.in_(position_ids)
    )
    stmt = (
        select(tenure_table.c.id)
        .where(
            tenure_table.c.merged_into_id.is_(None),
            tuple_(tenure_table.c[namespace], tenure_table.c[key]).in_(records),
        )
        .order_by(tenure_table.c.id)
    )
    await repick_tenures(conn, list((await conn.scalars(stmt)).all()))


async def repick_tenures_of_body(conn: AsyncConnection, body_id: int) -> None:
    """Recompute the picked columns of the live tenures in the body's own positions.

    For a body whose dissolution date moved. The positions of the bodies below it
    are left alone, since they do not read its dissolution.
    """
    stmt = select(position_table.c.id).where(position_table.c.body_id == body_id)
    positions = list((await conn.scalars(stmt)).all())
    await repick_tenures_of_positions(conn, positions)


async def refresh_tenures(conn: AsyncConnection, now: datetime) -> int:
    """Bring `ended_on` and the status of every live tenure up to `now`.

    For `cadre reprocess`: a write derives both from the dates as they stand then,
    so a current tenure whose end date goes by is only ended here, and a column
    added after the tenure was written is only filled here. Commits after each
    batch. Returns how many tenures changed.
    """
    changed = 0
    after = 0
    while True:
        stmt = (
            select(tenure_table)
            .where(
                tenure_table.c.id > after,
                tenure_table.c.merged_into_id.is_(None),
            )
            .order_by(tenure_table.c.id)
            .limit(SWEEP_BATCH)
        )
        tenures = [Tenure(**row._mapping) for row in await conn.execute(stmt)]
        if not tenures:
            return changed
        inputs = await tenure_date_inputs(conn, tenures)
        for tenure in tenures:
            picked = tenure.model_dump()
            died, dissolved, calendar = inputs[tenure.id]
            status = tenure_status_from_dates(
                picked, tenure.status, now, died, dissolved
            )
            values: dict[str, Any] = {
                "ended_on": tenure_ended_on(picked, now, died, calendar, dissolved),
                "status": status.value,
            }
            if differs(picked, values):
                values["changed_at"] = func.now()
                await update_resource(conn, tenure_table, tenure.id, values)
                changed += 1
        await conn.commit()
        after = tenures[-1].id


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
