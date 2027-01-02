"""Writing, folding, merging and deleting tenures, and repicking their columns."""

from collections.abc import Sequence
from datetime import datetime
from functools import partial
from itertools import batched
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite
from cadre.keys import NAMESPACE_EP
from cadre.logic.coded import differs
from cadre.logic.distinct import distinct_pairs
from cadre.logic.operation import Operation
from cadre.logic.reconcile.index import index_person
from cadre.logic.record import (
    ENDS,
    PERSON_END,
    POSITION_END,
    End,
    Saved,
    WriteTarget,
    resolve_records,
    resolve_ref,
    update_resource,
)
from cadre.logic.tenure.ends import (
    NamedEnds,
    claims_of,
    pick_ends,
    store_record_ends,
    store_written_ends,
    tenures_naming,
)
from cadre.logic.tenure.read import (
    TENURES,
    Dissolution,
    death_dates_of,
    dissolutions_of,
    get_tenure,
    holders_of,
    live_tenures_of_pair,
    pairs_with_several_tenures,
    resolve_ends,
    tenure_contexts,
    tenure_groups,
)
from cadre.logic.tenure.rules import (
    TenureContext,
    TermMatch,
    foldable_pairs,
    pick_tenure_columns,
    tenure_ended_on,
    tenure_status_from_dates,
    term_matches,
)
from cadre.logic.term import position_calendars
from cadre.logs import get_logger
from cadre.model import Tenure, TenureStatus, position_table, tenure_table
from cadre.shapes.common import RecordRef
from cadre.shapes.tenure import TenureSplit, TenureWrite

log = get_logger(__name__)
# Tenures per status batch or person-position pairs per folding batch.
SWEEP_BATCH = 100


async def write_tenure(
    conn: AsyncConnection,
    namespace: str | None,
    key: str | None,
    data: TenureWrite,
    op: Operation,
) -> Saved[Tenure]:
    """Create or update the tenure holding a record; returns it and whether created.

    Without a key, it creates one whose only record is its `ep` record.

    Each end given must name a record of an existing person or position. A `status`
    fact may only say `ended`: what is current changes with time, and two sources that
    state different things would need a rule for which one holds. The
    persons the tenure names before and after the write are reindexed, since the
    tenure is what links them to their positions.
    """
    for i, fact in enumerate((data.facts or {}).get("status", [])):
        if fact.value != TenureStatus.ended:
            msg = f"A status fact can only say 'ended', not {fact.value!r}"
            raise InvalidWrite(msg, loc=("body", "facts", "status", i))
    target = WriteTarget.of(namespace, key, data.same_as)
    refs = [r for r in (target.ref, *target.same_as) if r is not None]
    held = await resolve_records(conn, tenure_table.name, refs) if refs else {}
    existing_id, merged = await TENURES.resolve(conn, target, op)
    if merged and existing_id is not None:
        await pick_ends(conn, [existing_id])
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
    died = None
    dissolution = Dissolution()
    if person_id is not None:
        died = (await death_dates_of(conn, [person_id]))[person_id]
    calendar: dict[str, str] = {}
    if position_id is not None:
        dissolution = (await dissolutions_of(conn, [position_id]))[position_id]
        calendar = (await position_calendars(conn, [position_id])).get(position_id, {})
    context = TenureContext(
        died=died,
        dissolved=dissolution.date,
        territory_gone=dissolution.territory_gone,
        calendar=calendar,
    )
    tenure, created = await TENURES.save(
        conn,
        existing_id,
        columns,
        target,
        data.facts,
        op,
        pick=partial(pick_tenure_columns, context=context),
    )
    ref = target.ref or RecordRef(namespace=NAMESPACE_EP, key=str(tenure.id))
    attached = [r for r in refs if r not in held]
    await store_written_ends(conn, tenure, ref, attached, named=bool(resolved))
    if created:
        folded = await fold_tenure(conn, tenure, op)
        if folded is not None:
            tenure, created = folded, False
    holders.update(await holders_of(conn, tenure.id))
    for holder in sorted(holders):
        await index_person(conn, holder)
    return Saved(tenure, created)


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
    for a, b in await eligible_pairs(conn, person_id, position_id):
        if tenure.id in (a.id, b.id):
            survivor = await fold_pair(conn, a, b, op)
            return await get_tenure(conn, survivor)
    return None


async def eligible_pairs(
    conn: AsyncConnection, person_id: int, position_id: int
) -> list[TermMatch]:
    group = await live_tenures_of_pair(conn, person_id, position_id)
    matches = term_matches(group)
    if not matches:
        return []
    apart = await distinct_pairs(conn, tenure_table.name, [t.id for t in group])
    return foldable_pairs(matches, apart)


async def fold_pair(
    conn: AsyncConnection, a: Tenure, b: Tenure, op: Operation | None
) -> int:
    """Merge two tenures the strict rule says are one term; returns the survivor's id."""
    survivor = await TENURES.merge(conn, [a.id, b.id], op)
    await pick_ends(conn, [survivor])
    await repick_tenures(conn, [survivor])
    log.info("Folded tenures", survivor=survivor, loser=max(a.id, b.id))
    return survivor


async def fold_group(
    conn: AsyncConnection, person_id: int, position_id: int, eligible: list[TermMatch]
) -> int:
    """A fold can change the survivor's dates and inherited distinctions."""
    folded = 0
    while eligible:
        await fold_pair(conn, *eligible[0], None)
        folded += 1
        eligible = await eligible_pairs(conn, person_id, position_id)
    return folded


async def fold_duplicate_tenures(conn: AsyncConnection) -> int:
    """Catch duplicates brought together by person or position merges, committing per batch."""
    pairs = await pairs_with_several_tenures(conn)
    folded = candidates = 0
    for batch in batched(pairs, SWEEP_BATCH):
        groups = await tenure_groups(conn, batch)
        matches = {
            ends: found
            for ends, group in groups.items()
            if (found := term_matches(group))
        }
        candidates += len(matches)
        if matches:
            ids = {t.id for found in matches.values() for pair in found for t in pair}
            apart = await distinct_pairs(conn, tenure_table.name, ids)
            for (person, position), found in matches.items():
                assert person is not None and position is not None
                folded += await fold_group(
                    conn, person, position, foldable_pairs(found, apart)
                )
        await conn.commit()
    log.info("Checked tenure groups", groups=len(pairs), candidates=candidates)
    return folded


async def store_ends(conn: AsyncConnection, columns: dict[str, Any]) -> dict[str, int]:
    """Replace each given end by its namespace and key columns, in place.

    Return the resolved ids of the ends the write names.
    """
    resolved: dict[str, int] = {}
    for end in ENDS:
        if end.field in columns:
            ref: RecordRef = columns.pop(end.field)
            loc = ("body", end.field)
            resolved[end.field] = await resolve_ref(conn, end.resource.name, ref, loc)
            columns[end.namespace.name] = ref.namespace
            columns[end.key.name] = ref.key
    return resolved


async def delete_tenure(conn: AsyncConnection, tenure_id: int, op: Operation) -> None:
    """Delete a tenure and reindex the person it linked to a position."""
    holders = await holders_of(conn, tenure_id)
    await TENURES.delete(conn, tenure_id, op)
    for holder in sorted(holders):
        await index_person(conn, holder)


async def merge_tenures(
    conn: AsyncConnection, refs: Sequence[RecordRef], op: Operation
) -> Tenure:
    """Merge the tenures holding the records into one; returns the survivor."""
    survivor = await TENURES.merge_refs(conn, refs, op)
    await pick_ends(conn, [survivor])
    await repick_tenures(conn, [survivor])
    return await TENURES.get(conn, survivor)


async def split_tenure(
    conn: AsyncConnection, tenure_id: int, data: TenureSplit, op: Operation
) -> Tenure:
    """Move records of a tenure to a new one; returns the new tenure.

    It has the ends the split gives, else those the moved records name, else the
    source's. The new tenure is not folded: the split says that it is no other's
    term.
    """
    source = await get_tenure(conn, tenure_id)
    columns = data.given(creating=True)
    given = {end.field for end in ENDS if columns[end.field] is not None}
    columns = {
        name: value
        for name, value in columns.items()
        if name in given or name == "status"
    }
    await store_ends(conn, columns)
    columns = {**NamedEnds.of(source).columns, **columns}
    created = await TENURES.split(conn, tenure_id, data.records, columns, op)
    if given:
        ends = NamedEnds.of(await get_tenure(conn, created))
        await store_record_ends(conn, data.records, ends)
    await pick_ends(conn, [tenure_id, created])
    await repick_tenures(conn, [tenure_id, created])
    holders = await holders_of(conn, tenure_id) | await holders_of(conn, created)
    for holder in sorted(holders):
        await index_person(conn, holder)
    return await get_tenure(conn, created)


async def separate_tenures(
    conn: AsyncConnection, end: End, refs: Sequence[RecordRef], op: Operation
) -> None:
    """Take apart the tenures that a split of their person or position runs through.

    For the split, once the `refs` have moved. A tenure whose records all name the
    moved side follows it as it is. One that folds sources from both sides gives up
    the records of one side to a new tenure. Its own `ep` record decides which, as
    it can't leave. A record that doesn't say what it names stays.
    """
    moved = set(refs)
    for tenure in await tenures_naming(conn, end, refs):
        claims = await claims_of(conn, tenure.id)
        leaving = [c for c in claims if side(c.ends, end) in moved]
        staying = [c for c in claims if side(c.ends, end) not in moved]
        if not staying and side(NamedEnds.of(tenure), end) in moved:
            continue
        own = RecordRef(namespace=NAMESPACE_EP, key=str(tenure.id))
        if any(claim.ref == own for claim in leaving):
            leaving = staying
        if not leaving:
            continue
        columns = {**leaving[0].ends.columns, "status": TenureStatus.unknown.value}
        records = [claim.ref for claim in leaving]
        created = await TENURES.split(
            conn, tenure.id, records, columns, op, distinct=False
        )
        await pick_ends(conn, [tenure.id, created])
        await repick_tenures(conn, [tenure.id, created])
        log.info("Separated tenures", source=tenure.id, created=created)


def side(ends: NamedEnds, end: End) -> RecordRef:
    """Return the record that the ends name at one end."""
    return ends.person if end is PERSON_END else ends.position


async def repick_tenures(conn: AsyncConnection, ids: Sequence[int]) -> None:
    """Recompute the picked columns of tenures whose facts changed outside a write."""
    stmt = select(tenure_table).where(tenure_table.c.id.in_(ids))
    tenures = [Tenure(**row._mapping) for row in await conn.execute(stmt)]
    contexts = await tenure_contexts(conn, tenures)
    for tenure in tenures:
        pick = partial(pick_tenure_columns, context=contexts[tenure.id])
        await TENURES.repick(conn, [tenure.id], pick)


async def repick_tenures_of_positions(
    conn: AsyncConnection, position_ids: Sequence[int]
) -> None:
    """Recompute the picked columns of the live tenures in the positions.

    For a position whose dissolution date moved, since the `ended_on` and status
    of its tenures follow it.
    """
    stmt = (
        select(tenure_table.c.id)
        .where(
            tenure_table.c.merged_into_id.is_(None),
            POSITION_END.held_by(position_ids),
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
        contexts = await tenure_contexts(conn, tenures)
        for tenure in tenures:
            found, context = tenure.dates, contexts[tenure.id]
            status = tenure_status_from_dates(found, tenure.status, now, context)
            values: dict[str, Any] = {
                "ended_on": tenure_ended_on(found, now, context),
                "status": status.value,
            }
            if differs(tenure.model_dump(), values):
                values["changed_at"] = func.now()
                await update_resource(conn, tenure_table, tenure.id, values)
                changed += 1
        await conn.commit()
        after = tenures[-1].id
