"""Removal: the states in which cadre stops processing a person's data.

`active` and `lapsed` follow the person's exposure and are kept current by the sweep
in `cadre reprocess`; `restricted` and `suppressed` are decided by a human and outrank
them. Slimming deletes a removed person's facts and label, keeping their life dates,
records and tenures: a job writing by a known key reaches the
same person, and a new office still makes them exposed.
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
    fold_person,
    person_exposure,
    person_retention,
    system_cutoff,
    tenure_exposures,
)
from cadre.logic.fact import purge_facts, record_join
from cadre.logic.operation import Operation
from cadre.logic.person import get_person
from cadre.logic.reconcile import index_person
from cadre.logic.record import update_resource
from cadre.logic.tenure import live_tenures_of_persons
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


def lapse_start(person: Person, exposure: PersonExposure) -> date | None:
    """Return the first day nothing retains the person; None while something does.

    A person never retained, or discarded as a minor, lapses from their creation.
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
    """Return the status an exposure gives the person, and when they lapsed."""
    start = lapse_start(person, exposure)
    status = PersonStatus.active if start is None else PersonStatus.lapsed
    return status, start


async def computed_status(
    conn: AsyncConnection, person: Person, as_of: date
) -> tuple[PersonStatus, date | None]:
    """Return the status a person's exposure gives on a day, and when they lapsed."""
    return status_of(person, await person_exposure(conn, person, as_of))


async def batch_statuses(
    conn: AsyncConnection, persons: Sequence[Person], as_of: date
) -> list[tuple[PersonStatus, date | None]]:
    """Return `computed_status` for each of the persons, reading them in one go."""
    held = await live_tenures_of_persons(conn, [p.id for p in persons])
    tenures = [t for ts in held.values() for t in ts]
    answered = {e.tenure: e for e in await tenure_exposures(conn, tenures, as_of)}
    statuses = []
    for person in persons:
        own = [answered[t.id] for t in held.get(person.id, []) if t.id in answered]
        statuses.append(status_of(person, fold_person(person, own, as_of)))
    return statuses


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
    write to the person. A person is slimmed once they have been lapsed for
    `LAPSE_GRACE`, and again on every run that finds facts a job sent since.
    Commits after each batch. Returns how many statuses changed and how many persons were slimmed.
    """
    changed = slimmed = 0
    after = 0
    while True:
        stmt = (
            select(person_table)
            .where(
                person_table.c.id > after,
                person_table.c.merged_into_id.is_(None),
                person_table.c.status.not_in([s.value for s in DECIDED]),
            )
            .order_by(person_table.c.id)
            .limit(SWEEP_BATCH)
        )
        persons = [Person(**row._mapping) for row in await conn.execute(stmt)]
        if not persons:
            return changed, slimmed
        statuses = await batch_statuses(conn, persons, as_of)
        with_facts = await persons_with_facts(conn, [p.id for p in persons])
        for person, (status, start) in zip(persons, statuses, strict=True):
            if status != person.status:
                person = await set_status(conn, person, status)
                changed += 1
            if start is None or start + settings.LAPSE_GRACE > as_of:
                continue
            if person.label is not None or person.id in with_facts:
                await slim_person(conn, person)
                slimmed += 1
        await conn.commit()
        after = persons[-1].id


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
