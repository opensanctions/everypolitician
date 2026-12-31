"""Persons: reading, writing, merging and deleting them by record key."""

from collections.abc import Mapping, Sequence
from typing import Any

from rigour.langs import LangStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, InvalidWrite
from cadre.logic import dates
from cadre.logic.fact import facts_of
from cadre.logic.operation import Operation
from cadre.logic.reconcile.index import countries_of_persons, index_person
from cadre.logic.reconcile.query import in_territories, reconcile_rows, search
from cadre.logic.record import (
    PERSON_END,
    Saved,
    WriteTarget,
    records_for,
    resolve_ref,
    sort_order,
)
from cadre.logic.resource import Resource
from cadre.logic.tenure.read import live_tenure_ids_of_person
from cadre.logic.tenure.write import repick_tenures, separate_tenures
from cadre.logic.territory import expand_territories
from cadre.logic.text import pick_label
from cadre.model import DECIDED, REMOVED, Person, PersonStatus, person_table
from cadre.shapes.common import ListSort, RecordRef, SortOrder
from cadre.shapes.person import (
    PersonDetail,
    PersonHit,
    PersonRead,
    PersonSplit,
    PersonWrite,
)
from cadre.shapes.reconcile import ReconcileQuery, TerritoryScope

RESOURCE = person_table.name
# How many persons the repick sweep reads and commits at once.
SWEEP_BATCH = 100


async def check_undecided(conn: AsyncConnection, ids: Sequence[int]) -> None:
    """Refuse a merge that involves a restricted or suppressed person."""
    decided = await decided_person(conn, ids)
    if decided is not None:
        raise Conflict(f"Person {decided.id} is {decided.status} and is not merged")


PERSONS = Resource(person_table, Person, check_before=check_undecided)


async def get_person(conn: AsyncConnection, person_id: int) -> Person:
    return await PERSONS.get(conn, person_id)


async def get_person_by_key(conn: AsyncConnection, namespace: str, key: str) -> Person:
    return await PERSONS.get_by_key(conn, namespace, key)


async def undecided_persons(
    conn: AsyncConnection, after: int, limit: int
) -> list[Person]:
    """Read the next batch of live persons without a restriction or suppression."""
    stmt = (
        select(person_table)
        .where(
            person_table.c.id > after,
            person_table.c.merged_into_id.is_(None),
            person_table.c.status.not_in([s.value for s in DECIDED]),
        )
        .order_by(person_table.c.id)
        .limit(limit)
    )
    return [Person(**row._mapping) for row in await conn.execute(stmt)]


async def list_persons(
    conn: AsyncConnection,
    limit: int,
    offset: int,
    *,
    withhold_restricted: bool = False,
    query: str | None = None,
    statuses: list[PersonStatus] | None = None,
    territories: list[int] | None = None,
    sort: ListSort | None = None,
    order: SortOrder = SortOrder.asc,
) -> tuple[list[Person], int]:
    """List persons, optionally filtered by a search of the reconcile index, status
    and the territories they held office in or are of, leaving out restricted ones
    when the caller may not see them.

    A territory reaches every territory below it, so a country lists everyone who
    held a position anywhere in it, and its nationals and citizens.
    """
    conditions = []
    if withhold_restricted:
        conditions.append(person_table.c.status != PersonStatus.restricted.value)
    if query and (found := search(person_table, query)) is not None:
        conditions.append(found)
    if statuses:
        conditions.append(person_table.c.status.in_(statuses))
    if territories:
        below = await expand_territories(conn, territories, TerritoryScope.below)
        conditions.append(in_territories(below))
    return await PERSONS.page(
        conn,
        conditions,
        limit=limit,
        offset=offset,
        order=sort_order(person_table, sort, order),
    )


async def write_person(
    conn: AsyncConnection,
    namespace: str | None,
    key: str | None,
    data: PersonWrite,
    op: Operation,
) -> Saved[Person]:
    """Create or update the person holding a record; returns it and whether created.

    Without a key, it creates one whose only record is its `ep` record.

    A death date the write changes, or a `same_as` merge brings, is carried into the
    person's tenures, whose `ended_on` and status follow it. A suppressed person
    takes no writes.
    """
    target = WriteTarget.of(namespace, key, data.same_as)
    existing_id, merged = await PERSONS.resolve(conn, target, op)
    stored = None if existing_id is None else await get_person(conn, existing_id)
    if stored is not None and stored.status == PersonStatus.suppressed:
        msg = f"Person {stored.id} is suppressed and takes no writes"
        raise InvalidWrite(msg, loc=("path",))
    columns = data.given(creating=existing_id is None)
    person, created = await PERSONS.save(
        conn,
        existing_id,
        columns,
        target,
        data.facts,
        op,
        pick=pick_person_columns,
    )
    # A merge fills the survivor's death from a loser before `stored` is read, so
    # the dates agree while the loser's tenures are still picked against its life.
    if merged or stored is None or stored.death_date != person.death_date:
        await repick_tenures(conn, await live_tenure_ids_of_person(conn, person.id))
    await index_person(conn, person.id)
    return Saved(person, created)


def pick_person_columns(
    facts: Mapping[str, Sequence[LangStr]], columns: Mapping[str, Any]
) -> dict[str, Any]:
    """Pick a person's life dates from its facts, and its label when it has none.

    Each date is the earliest of the most precise values, so of two death dates the
    one that ends a tenure sooner wins. A label a write or a job set stays; a create
    with neither a label nor a name or alias to pick one from is refused. A slimmed
    person keeps their life dates where no fact gives one, while they
    are removed or still without a label, since their status reads them.
    """
    existing = "id" in columns
    slimmed = existing and (
        columns.get("status") in REMOVED or columns.get("label") is None
    )
    picked: dict[str, Any] = {}
    for column, prop in (("birth_date", "birthDate"), ("death_date", "deathDate")):
        value = dates.earliest(facts.get(prop, []))
        stored = columns.get(column)
        if value is None and slimmed and stored is not None:
            value = stored
        picked[column] = value
    if columns.get("label") is None:
        label = pick_label(facts.get("name", []), facts.get("alias", []))
        if label is None and not existing:
            msg = "A person needs a label, or a name or alias fact to pick one from"
            raise InvalidWrite(msg, loc=("body", "label"))
        picked["label"] = label
    return picked


async def repick_persons(conn: AsyncConnection) -> None:
    """Recompute the picked columns of every live person.

    For `cadre reprocess`: a column added after the facts were written is only
    filled here. The tenures of a person whose death date moves are not repicked
    here; the tenure sweep that follows reads the columns. Commits after each batch.
    """
    after = 0
    while True:
        stmt = (
            select(person_table.c.id)
            .where(person_table.c.id > after, person_table.c.merged_into_id.is_(None))
            .order_by(person_table.c.id)
            .limit(SWEEP_BATCH)
        )
        ids = list((await conn.scalars(stmt)).all())
        if not ids:
            return
        await PERSONS.repick(conn, ids, pick_person_columns)
        await conn.commit()
        after = ids[-1]


async def delete_person(conn: AsyncConnection, person_id: int, op: Operation) -> None:
    """Delete a person and their records, unless something still refers to them.

    A restricted or suppressed person is refused: deleting frees their records, so
    the next import would recreate them as if nothing had been decided.
    """
    decided = await decided_person(conn, [person_id])
    if decided is not None:
        msg = f"Person {person_id} is {decided.status} and is not deleted"
        raise InvalidWrite(msg, loc=("path",))
    await PERSONS.delete(conn, person_id, op)


async def decided_person(conn: AsyncConnection, ids: Sequence[int]) -> Person | None:
    """Return the first of the persons that is restricted or suppressed, if any.

    A human has decided about such a person's data, so changes that would erase it or
    move it between persons wait until the decision is lifted.
    """
    stmt = (
        select(person_table)
        .where(
            person_table.c.id.in_(ids),
            person_table.c.status.in_([s.value for s in DECIDED]),
        )
        .order_by(person_table.c.id)
        .limit(1)
    )
    row = (await conn.execute(stmt)).first()
    return None if row is None else Person(**row._mapping)


async def merge_persons(
    conn: AsyncConnection, refs: Sequence[RecordRef], op: Operation
) -> Person:
    """Merge the persons holding the records into one; returns the survivor.

    The survivor's columns are repicked from the facts the losers brought, and its
    tenures follow a death date that moved.
    """
    survivor = await PERSONS.merge_refs(conn, refs, op)
    await refresh_person(conn, survivor)
    return await PERSONS.get(conn, survivor)


async def split_person(
    conn: AsyncConnection, person_id: int, data: PersonSplit, op: Operation
) -> Person:
    """Move records of a person to a new one, or to the one given; returns it.

    Tenures follow the records they name, and one that folds sources from both sides
    is taken apart. The new person is out of scope since the day the old one is, so
    that a split does not hold their data longer. A restricted or suppressed person
    is not split.
    """
    source = await get_person(conn, person_id)
    if source.status in DECIDED:
        raise Conflict(f"Person {source.id} is {source.status} and is not split")
    if data.into is not None:
        decided = await decided_person(conn, [data.into])
        if decided is not None:
            msg = f"Person {decided.id} is {decided.status} and takes no records"
            raise Conflict(msg, loc=("body", "into"))
        target = await PERSONS.split_into(conn, person_id, data.into, data.records, op)
    else:
        columns = data.given(creating=True)
        if source.out_of_scope_since is not None:
            columns["out_of_scope_since"] = source.out_of_scope_since
        target = await PERSONS.split(
            conn, person_id, data.records, columns, op, pick=pick_person_columns
        )
    await separate_tenures(conn, PERSON_END, data.records, op)
    await refresh_person(conn, person_id)
    await refresh_person(conn, target)
    return await get_person(conn, target)


async def refresh_person(conn: AsyncConnection, person_id: int) -> None:
    """Repick and reindex a person whose facts changed outside a write.

    For a merge, which brings the losers' facts, and for retiring facts. The live
    tenures are repicked too, since the death date may have moved.
    """
    await PERSONS.repick(conn, [person_id], pick_person_columns)
    await repick_tenures(conn, await live_tenure_ids_of_person(conn, person_id))
    await index_person(conn, person_id)


async def read_persons(
    conn: AsyncConnection, persons: list[Person]
) -> list[PersonRead]:
    """Build read shapes for several persons with one query each for their records
    and their countries."""
    ids = [p.id for p in persons]
    records = await records_for(conn, RESOURCE, ids)
    countries = await countries_of_persons(conn, ids)
    return [PersonRead.of(p, records[p.id], countries.get(p.id, [])) for p in persons]


async def reconcile_persons(
    conn: AsyncConnection, query: ReconcileQuery
) -> tuple[list[PersonHit], int]:
    """Rank persons against the query; returns one page of hits and the total."""
    like = None
    if query.like is not None:
        like = await resolve_ref(conn, RESOURCE, query.like, ("body", "like"))
    scope = await expand_territories(conn, query.territory, query.territory_scope)
    rows, scores, total = await reconcile_rows(conn, person_table, query, scope, like)
    reads = await read_persons(conn, [Person(**row) for row in rows])
    return [PersonHit(**r.model_dump(), score=scores[r.id]) for r in reads], total


async def read_person(conn: AsyncConnection, person: Person) -> PersonDetail:
    """Build the read shape of one person, with its live facts."""
    read = (await read_persons(conn, [person]))[0]
    facts = await facts_of(conn, RESOURCE, person.id)
    return PersonDetail(**read.model_dump(), facts=facts)
