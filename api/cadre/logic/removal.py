"""Removal: the states in which cadre stops processing a person's data.

`active`, `grace` and `lapsed` follow exposure and the clock. The sweep in
`cadre reprocess` keeps them current. Human decisions to restrict or suppress
a person take precedence. Slimming deletes the facts and label but keeps life
dates, records and tenures so a new office can bring the same person back.
"""

from collections.abc import Sequence
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre import settings
from cadre.authz import Action, Authz, Resource
from cadre.exc import InvalidWrite
from cadre.logic.coded import drop_index_row
from cadre.logic.exposure import (
    ONE_DAY,
    person_exposure,
    person_exposures,
    person_retention,
    system_cutoff,
)
from cadre.logic.fact import purge_facts, record_join
from cadre.logic.operation import Operation
from cadre.logic.person import get_person, undecided_persons
from cadre.logic.reconcile import index_person
from cadre.logic.record import update_resource
from cadre.model import (
    DECIDED,
    Person,
    PersonStatus,
    fact_table,
    person_table,
    record_table,
)
from cadre.shapes.exposure import Discard, PersonExposure

# How many persons the status sweep reads and commits at once.
SWEEP_BATCH = 100

# Lapse is off while the retention model is settled: a person nothing retains stays
# in grace and is never slimmed. System discards still lapse and are slimmed.
LAPSE = False


def lapse_start(person: Person, exposure: PersonExposure) -> date | None:
    """Return the first day nothing retains the person; None while something does.

    For a person never retained or discarded as a minor, count from creation.
    """
    if exposure.retained:
        return None
    if exposure.discarded == Discard.minor:
        return person.created_at.date()
    retentions = [t.retention for t in exposure.tenures if t.retention is not None]
    cutoff = system_cutoff(person.birth_date, person.death_date)
    _, last = person_retention(retentions, cutoff, exposure.as_of)
    if last is None:
        return person.created_at.date()
    return last + ONE_DAY


def status_of(
    person: Person, exposure: PersonExposure
) -> tuple[PersonStatus, date | None]:
    """Return the computed status and the first day the sweep may slim the person.

    System discards skip visible grace but keep the same deletion deadline.
    """
    start = lapse_start(person, exposure)
    if start is None:
        return PersonStatus.active, None
    if exposure.discarded is None and not LAPSE:
        return PersonStatus.grace, None
    slim_on = start + settings.LAPSE_GRACE
    if exposure.discarded is None and exposure.as_of < slim_on:
        return PersonStatus.grace, slim_on
    return PersonStatus.lapsed, slim_on


async def computed_status(
    conn: AsyncConnection, person: Person, as_of: date
) -> tuple[PersonStatus, date | None]:
    """Return the status a person's exposure gives on a day, and the slimming deadline."""
    return status_of(person, await person_exposure(conn, person, as_of))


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
    precision: a year reads as its last day, so coarsening would move the cutoff up
    to a year later and bring a lapsed person back as active with none of their data.
    """
    await purge_facts(conn, person_table.name, person.id)
    values = {"label": None, "changed_at": func.now()}
    await update_resource(conn, person_table, person.id, values)
    await drop_index_row(conn, person_table.name, str(person.id))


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
    """Set every undecided person's computed status, and slim the long lapsed.

    For `cadre reprocess`: lapse moves with the clock and with policy, without a
    write to the person. Slim at the deadline and again on every run that
    finds facts a job sent since.
    Commits after each batch. Returns how many statuses changed and how many persons were slimmed.
    """
    changed = slimmed = 0
    after = 0
    while persons := await undecided_persons(conn, after, SWEEP_BATCH):
        batch = await person_exposures(conn, persons, as_of)
        with_facts = await persons_with_facts(conn, [p.id for p in persons])
        for person, exposure, _ in batch:
            status, slim_on = status_of(person, exposure)
            if status != person.status:
                person = await set_status(conn, person, status)
                changed += 1
            if slim_on is None or slim_on > as_of:
                if status == PersonStatus.lapsed and person.label is not None:
                    await drop_index_row(conn, person_table.name, str(person.id))
                continue
            if person.label is not None or person.id in with_facts:
                await slim_person(conn, person)
                slimmed += 1
        await conn.commit()
        after = persons[-1].id
    return changed, slimmed


def withheld(authz: Authz, person: Person) -> bool:
    """Tell whether a caller sees only a person's id, status and records.

    A restricted person's data is kept but not used, so it is shown only to callers
    who may decide about it.
    """
    return person.status == PersonStatus.restricted and not authz.can(
        Resource.person, Action.remove
    )


def require_visible(authz: Authz, person: Person) -> None:
    """Refuse a read that would show a restricted person's data to a caller who may
    not decide about it."""
    if person.status == PersonStatus.restricted:
        authz.require(Resource.person, Action.remove)


def redact(person: Person) -> Person:
    """Return the person with their label and life dates left out."""
    return person.model_copy(
        update={"label": None, "birth_date": None, "death_date": None}
    )


async def restrict_person(
    conn: AsyncConnection, person_id: int, op: Operation
) -> Person:
    """Keep a person's data but stop using it while a dispute is open.

    The person leaves the reconcile index until the restriction is lifted.
    """
    person = await get_person(conn, person_id)
    if person.status != PersonStatus.restricted:
        op.touch(person_table.name, person_id)
    restricted = await set_status(conn, person, PersonStatus.restricted)
    await drop_index_row(conn, person_table.name, str(person_id))
    return restricted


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
    """Lift a restriction or suppression; the person takes the status exposure gives."""
    person = await get_person(conn, person_id)
    if person.status not in DECIDED:
        msg = f"Person {person.id} is {person.status}, not restricted or suppressed"
        raise InvalidWrite(msg, loc=("path",))
    op.touch(person_table.name, person_id)
    status, _ = await computed_status(conn, person, as_of)
    released = await set_status(conn, person, status)
    await index_person(conn, person_id)
    return released
