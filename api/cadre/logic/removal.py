"""Removal: what cadre may hold about a person, and deleting what it may not.

`active`, `pending` and `removed` follow a person's tenures, their life dates and
the clock, and the sweep in `cadre reprocess` keeps them current. Human decisions
to restrict or suppress a person take precedence. Slimming deletes the facts and
label but keeps life dates, records and tenures, which are all the status reads,
so a new office brings the same person back.
"""

from collections.abc import Sequence
from datetime import date
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.authz import Action, Authz, Resource
from cadre.exc import InvalidWrite
from cadre.logic.coded import drop_index_row
from cadre.logic.exposure import person_exposure, person_exposures
from cadre.logic.fact import purge_facts, record_join
from cadre.logic.operation import Operation
from cadre.logic.person import get_person, undecided_persons
from cadre.logic.reconcile.index import index_person
from cadre.logic.record import update_resource
from cadre.model import (
    DECIDED,
    Person,
    PersonStatus,
    fact_table,
    person_table,
    record_table,
)
from cadre.shapes.exposure import PersonExposure

# How many persons the status sweep reads and commits at once.
SWEEP_BATCH = 100


def status_of(exposure: PersonExposure) -> PersonStatus:
    """Return the status a person's exposure gives on its day.

    Removed once a system rule discards them or a clock has run out, pending
    while a clock runs, active otherwise.
    """
    due = exposure.remove_on is not None and exposure.remove_on <= exposure.as_of
    if exposure.discarded is not None or due:
        return PersonStatus.removed
    if exposure.pending is not None:
        return PersonStatus.pending
    return PersonStatus.active


def scope_date(person: Person, exposure: PersonExposure) -> date | None:
    """Return the day to store as the first the person was found out of scope.

    The stored day stands while they stay out, so importing them again does not
    restart the clock; it is cleared once a tenure puts them in scope.
    """
    if exposure.in_scope:
        return None
    return person.out_of_scope_since or exposure.as_of


async def settle(
    conn: AsyncConnection, person: Person, exposure: PersonExposure
) -> Person:
    """Store the status and out-of-scope day a person's exposure gives."""
    values: dict[str, Any] = {
        "status": status_of(exposure).value,
        "out_of_scope_since": scope_date(person, exposure),
    }
    if all(getattr(person, column) == value for column, value in values.items()):
        return person
    values["changed_at"] = func.now()
    return Person(**await update_resource(conn, person_table, person.id, values))


async def persons_with_facts(
    conn: AsyncConnection, person_ids: Sequence[int]
) -> set[int]:
    """Return the persons any fact row, retired ones included, sits on the records of."""
    if not person_ids:
        return set()
    stmt = (
        select(record_table.c.resource_id)
        .distinct()
        .join(fact_table, record_join())
        .where(
            record_table.c.resource == person_table.name,
            record_table.c.resource_id.in_(person_ids),
        )
    )
    return set((await conn.scalars(stmt)).all())


async def slim_person(conn: AsyncConnection, person: Person) -> None:
    """Delete a person's facts and label, and keep their life dates as they are.

    The dates keep the system rules and the tenures' ends working. They stay at full
    precision: a year reads as its last day, so coarsening would move the day a dead
    person is removed up to a year later and bring them back with none of their data.
    """
    await purge_facts(conn, person_table.name, person.id)
    values = {"label": None, "changed_at": func.now()}
    await update_resource(conn, person_table, person.id, values)
    await drop_index_row(conn, person_table.name, person.id)


async def set_status(
    conn: AsyncConnection, person: Person, status: PersonStatus
) -> Person:
    if person.status == status:
        return person
    values = {"status": status.value, "changed_at": func.now()}
    return Person(**await update_resource(conn, person_table, person.id, values))


async def refresh_person_statuses(
    conn: AsyncConnection, as_of: date
) -> tuple[int, int]:
    """Set every undecided person's computed status, and slim the removed.

    For `cadre reprocess`: a status moves with the clock, with a tenure and with
    policy, without a write to the person. A removed person is slimmed, and again
    on every run that finds facts a job sent since.
    Commits after each batch. Returns how many statuses changed and how many persons were slimmed.
    """
    changed = slimmed = 0
    after = 0
    while persons := await undecided_persons(conn, after, SWEEP_BATCH):
        batch = await person_exposures(conn, persons, as_of)
        with_facts = await persons_with_facts(conn, [p.id for p in persons])
        for person, exposure, _ in batch:
            settled = await settle(conn, person, exposure)
            if settled.status != person.status:
                changed += 1
            if settled.status != PersonStatus.removed:
                continue
            if settled.label is not None or settled.id in with_facts:
                await slim_person(conn, settled)
                slimmed += 1
        await conn.commit()
        after = persons[-1].id
    return changed, slimmed


def withheld(authz: Authz, person: Person) -> bool:
    """Tell whether a caller sees only a person's id, status and records.

    A restricted person's data is kept while a dispute is open, and shown only to
    callers who may decide about it.
    """
    return person.status == PersonStatus.restricted and not authz.can(
        Resource.person, Action.remove
    )


def require_visible(authz: Authz, person: Person) -> None:
    """Refuse a read that would show a restricted person's data to a caller who may
    not decide about it."""
    if person.status == PersonStatus.restricted:
        authz.require(Resource.person, Action.remove)


def redact[P: Person](person: P) -> P:
    """Return the person, or a read of them, with only id, status and records."""
    update: dict[str, object] = {"label": None, "birth_date": None, "death_date": None}
    if "country_ids" in type(person).model_fields:
        update["country_ids"] = []
    return person.model_copy(update=update)


async def restrict_person(
    conn: AsyncConnection, person_id: int, op: Operation
) -> Person:
    """Keep a person's data while a dispute is open, out of the sweep's reach.

    The person stays in the reconcile index, so that new data still lands on them.
    """
    person = await get_person(conn, person_id)
    if person.status != PersonStatus.restricted:
        op.touch(person_table.name, person_id)
    return await set_status(conn, person, PersonStatus.restricted)


async def suppress_person(
    conn: AsyncConnection, person_id: int, op: Operation
) -> Person:
    """Stop processing a person's data after a successful objection or erasure.

    The person is slimmed at once and takes no writes until the decision is lifted.
    """
    person = await get_person(conn, person_id)
    if person.status != PersonStatus.suppressed:
        op.touch(person_table.name, person_id)
    await slim_person(conn, person)
    return await set_status(
        conn, await get_person(conn, person_id), PersonStatus.suppressed
    )


async def release_person(
    conn: AsyncConnection, person_id: int, as_of: date, op: Operation
) -> Person:
    """Lift a restriction or suppression; the person takes the status their tenures
    and life dates give on the day."""
    person = await get_person(conn, person_id)
    if person.status not in DECIDED:
        msg = f"Person {person.id} is {person.status}, not restricted or suppressed"
        raise InvalidWrite(msg, loc=("path",))
    op.touch(person_table.name, person_id)
    released = await settle(conn, person, await person_exposure(conn, person, as_of))
    await index_person(conn, person_id)
    return released
