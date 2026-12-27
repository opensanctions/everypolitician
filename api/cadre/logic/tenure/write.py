"""Writing, folding, merging and deleting tenures, and repicking their columns."""

from collections.abc import Sequence
from datetime import datetime
from functools import partial
from itertools import combinations
from typing import Any

from sqlalchemy import func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict
from cadre.logic.coded import differs
from cadre.logic.fact import repick, save_with_facts
from cadre.logic.merge import merge_by_refs, merge_resources, resolve_target
from cadre.logic.operation import Operation
from cadre.logic.reconcile.index import index_person
from cadre.logic.record import (
    delete_resource,
    get_resource,
    record_columns,
    resolve_ref,
    update_resource,
)
from cadre.logic.tenure.read import (
    ENDS,
    death_dates_of,
    dissolution_dates_of,
    get_tenure,
    holders_of,
    live_tenures_of_pair,
    pairs_with_several_tenures,
    resolve_ends,
    tenure_date_inputs,
)
from cadre.logic.tenure.rules import (
    compatible_tenures,
    foldable_pair,
    mutual_term_match,
    pick_tenure_columns,
    tenure_ended_on,
    tenure_status_from_dates,
)
from cadre.logic.term import position_calendars
from cadre.logs import get_logger
from cadre.model import Tenure, position_table, record_table, tenure_table
from cadre.shapes.common import RecordRef
from cadre.shapes.tenure import TenureWrite

log = get_logger(__name__)
# How many tenures the status sweep reads and commits at once.
SWEEP_BATCH = 100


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
