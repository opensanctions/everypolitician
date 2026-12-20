from collections.abc import Awaitable, Callable
from datetime import date, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre import settings
from cadre.exc import Conflict, InvalidWrite
from cadre.logic.exposure import shift_years
from cadre.logic.operation import Operation
from cadre.logic.person import (
    delete_person,
    get_person,
    merge_persons,
    read_person,
    repick_persons,
    write_person,
)
from cadre.logic.position import write_position
from cadre.logic.regime import write_rule
from cadre.logic.removal import (
    refresh_person_statuses,
    release_person,
    restrict_person,
    suppress_person,
)
from cadre.logic.retire import retire_facts, retire_record_facts
from cadre.logic.tenure import live_tenure_ids_of_person, write_tenure
from cadre.logic.territory import write_territory
from cadre.logic.types import write_position_type
from cadre.model import (
    Account,
    Level,
    Person,
    PersonStatus,
    Role,
    Scope,
    Status,
    fact_table,
    person_table,
    reconcile_table,
)
from cadre.shapes.common import RecordRef
from cadre.shapes.fact import FactWrite
from cadre.shapes.person import PersonWrite
from cadre.shapes.position import PositionWrite
from cadre.shapes.regime import RuleLink, RuleWrite
from cadre.shapes.tenure import TenureWrite
from cadre.shapes.territory import TerritoryWrite
from cadre.shapes.types import PositionTypeWrite

ACTIVE, PENDING, REMOVED, RESTRICTED, SUPPRESSED = PersonStatus
GRACE = settings.OUT_OF_SCOPE_GRACE.days


def ref(namespace: str, key: str) -> RecordRef:
    return RecordRef(namespace=namespace, key=key)


def facts(**props: str) -> dict[str, list[FactWrite]]:
    return {prop: [FactWrite(value=value)] for prop, value in props.items()}


@pytest_asyncio.fixture
async def olaf(conn: AsyncConnection, seeded: None, op: Operation) -> Person:
    """A person whose one tenure in a covered office ended on 2020-05-03."""
    de = TerritoryWrite(code="de", label="Germany", level=Level.national)
    await write_territory(conn, "rigour", "de", de, op)
    for code in ("unclassified", "other_position", "honour"):
        position_type = PositionTypeWrite(role=Role.head, label=code)
        await write_position_type(conn, code, position_type, op)
    kept = RuleWrite(
        regime_code="A",
        label="A-3",
        levels=[Level.national],
        scope=Scope.domestic,
        after_office_minimum=0,
        after_office_maximum=10,
        position_types=[RuleLink(type="government.junior")],
    )
    await write_rule(conn, "A-3", kept, op)
    for key in ("Q1", "Q2"):
        position = PositionWrite(
            label=key,
            territory=ref("rigour", "de"),
            position_type_code="government.junior",
        )
        await write_position(conn, "wikidata", key, position, op)
    data = PersonWrite(facts=facts(name="Olaf Scholz", birthDate="1958-06-14"))
    person, _ = await write_person(conn, "wikidata", "Q10", data, op)
    await hold(conn, op, "T1", "Q1", endDate="2020-05-03")
    await conn.commit()
    return person


async def hold(
    conn: AsyncConnection,
    op: Operation,
    key: str,
    position: str,
    **dates: str,
) -> None:
    held = TenureWrite(
        person=ref("wikidata", "Q10"),
        position=ref("wikidata", position),
        facts=facts(**dates),
    )
    await write_tenure(conn, "test", key, held, op)


async def person_fact_rows(conn: AsyncConnection) -> int:
    stmt = select(func.count()).where(fact_table.c.resource == "person")
    return await conn.scalar(stmt) or 0


async def indexed(conn: AsyncConnection, person: Person) -> bool:
    stmt = select(reconcile_table.c.key).where(
        reconcile_table.c.resource == "person",
        reconcile_table.c.key == str(person.id),
    )
    return (await conn.execute(stmt)).first() is not None


async def align(
    conn: AsyncConnection, op: Operation, key: str, **columns: object
) -> None:
    data = PositionWrite.model_validate(columns)
    await write_position(conn, "wikidata", key, data, op)


def start_of(person: Person) -> date:
    assert person.out_of_scope_since is not None
    return person.out_of_scope_since


@pytest.mark.parametrize(
    ("office", "born", "died", "days", "status"),
    [
        ({}, 60, None, 3650, ACTIVE),
        ({"position_type_code": None}, 60, None, 3650, ACTIVE),
        ({"position_type_code": "unclassified"}, 60, None, 3650, ACTIVE),
        ({"position_type_code": "other_position"}, 60, None, GRACE - 1, PENDING),
        ({"position_type_code": "other_position"}, 60, None, GRACE, REMOVED),
        ({"position_type_code": "honour"}, 60, None, GRACE, REMOVED),
        ({"status": Status.historical}, 60, None, GRACE, REMOVED),
        (None, 60, None, GRACE - 1, PENDING),
        (None, 60, None, GRACE, REMOVED),
        ({}, 60, 5, 0, PENDING),
        ({}, 60, 5, 1, REMOVED),
        (None, 60, 1, GRACE, REMOVED),
        ({}, 121, None, 0, REMOVED),
        ({}, 121, 4, 0, PENDING),
        ({}, 17, None, 0, REMOVED),
    ],
    ids=[
        "a former holder of a covered office",
        "an office with no type",
        "an unclassified office",
        "an office out of scope, inside the grace",
        "an office out of scope, past the grace",
        "a type no rule covers there",
        "a historical office",
        "no tenures, inside the grace",
        "no tenures, past the grace",
        "dead for five years to the day",
        "dead for longer",
        "dead and out of scope: the earlier clock",
        "presumed dead",
        "old with a recent death date",
        "a minor",
    ],
)
@pytest.mark.asyncio
async def test_status_follows_scope_life_dates_and_the_clock(
    conn: AsyncConnection,
    olaf: Person,
    op: Operation,
    office: dict[str, object] | None,
    born: int,
    died: int | None,
    days: int,
    status: PersonStatus,
) -> None:
    start = start_of(olaf)
    life = {"birthDate": shift_years(start, -born).isoformat()}
    if died is not None:
        life["deathDate"] = shift_years(start, -died).isoformat()
    data = PersonWrite(facts=facts(name="Bruna", **life))
    person, _ = await write_person(conn, "wikidata", "Q11", data, op)
    if office is not None:
        await align(conn, op, "Q2", **office)
        held = TenureWrite(
            person=ref("wikidata", "Q11"),
            position=ref("wikidata", "Q2"),
            facts=facts(startDate="2005-11-22", endDate="2009-10-28"),
        )
        await write_tenure(conn, "test", "T3", held, op)
    await refresh_person_statuses(conn, start + timedelta(days=days))
    assert (await get_person(conn, person.id)).status == status


@pytest.mark.asyncio
async def test_the_out_of_scope_day_is_kept_while_out_and_cleared_in_scope(
    conn: AsyncConnection, olaf: Person, op: Operation
) -> None:
    start = start_of(olaf)
    await refresh_person_statuses(conn, start + timedelta(days=10))
    scoped = await get_person(conn, olaf.id)
    assert (scoped.status, scoped.out_of_scope_since) == (ACTIVE, None)

    await align(conn, op, "Q1", position_type_code="other_position")
    left = start + timedelta(days=50)
    await refresh_person_statuses(conn, left)
    await write_person(conn, "wikidata", "Q10", PersonWrite(label="Olaf"), op)
    await refresh_person_statuses(conn, left + timedelta(days=GRACE - 1))
    out = await get_person(conn, olaf.id)
    assert (out.status, out.out_of_scope_since) == (PENDING, left)

    await refresh_person_statuses(conn, left + timedelta(days=GRACE))
    assert (await get_person(conn, olaf.id)).status == REMOVED


@pytest.mark.asyncio
async def test_removal_slims_a_person_to_records_tenures_and_life_dates(
    conn: AsyncConnection,
    olaf: Person,
    account: Account,
    op: Operation,
) -> None:
    other = PersonWrite(label="X")
    alias = (await write_person(conn, "zavod", "x", other, op))[0]
    await merge_persons(conn, [ref("wikidata", "Q10"), ref("zavod", "x")], op)
    name = (await read_person(conn, olaf)).facts["name"]
    await retire_facts(conn, op, [f.id for f in name])
    assert alias.id > olaf.id
    await align(conn, op, "Q1", position_type_code="other_position")
    due = start_of(olaf) + timedelta(days=GRACE)

    assert await refresh_person_statuses(conn, due - timedelta(days=1)) == (0, 0)
    kept = await get_person(conn, olaf.id)
    assert kept.status == PENDING and await indexed(conn, kept)
    assert kept.label == "Olaf Scholz" and await person_fact_rows(conn) > 0

    assert await refresh_person_statuses(conn, due) == (1, 1)
    slim = await read_person(conn, await get_person(conn, olaf.id))
    assert (slim.label, slim.birth_date, slim.facts) == (None, "1958-06-14", {})
    assert {(r.namespace, r.key) for r in slim.records} >= {
        ("wikidata", "Q10"),
        ("zavod", "x"),
    }
    assert len(await live_tenure_ids_of_person(conn, olaf.id)) == 1
    assert not await indexed(conn, olaf)

    await write_person(conn, "wikidata", "Q10", PersonWrite(facts=facts(name="O")), op)
    assert not await indexed(conn, olaf)
    await repick_persons(conn)
    assert (await get_person(conn, olaf.id)).birth_date == "1958-06-14"
    assert await refresh_person_statuses(conn, due) == (0, 1)
    assert await person_fact_rows(conn) == 0


@pytest.mark.asyncio
async def test_a_new_office_makes_a_removed_person_active_again(
    conn: AsyncConnection,
    olaf: Person,
    account: Account,
    op: Operation,
) -> None:
    await align(conn, op, "Q1", position_type_code="other_position")
    due = start_of(olaf) + timedelta(days=GRACE)
    await refresh_person_statuses(conn, due)
    assert (await get_person(conn, olaf.id)).status == REMOVED
    await hold(conn, op, "T2", "Q2", startDate="2020-12-01")
    await refresh_person_statuses(conn, due)
    await repick_persons(conn)
    back = await get_person(conn, olaf.id)
    assert (back.status, back.label, back.birth_date) == (ACTIVE, None, "1958-06-14")
    assert back.out_of_scope_since is None

    data = PersonWrite(facts=facts(name="Olaf Scholz"))
    named, _ = await write_person(conn, "wikidata", "Q10", data, op)
    assert named.label == "Olaf Scholz" and await indexed(conn, olaf)


@pytest.mark.asyncio
async def test_the_sweep_leaves_a_decided_person_alone(
    conn: AsyncConnection,
    olaf: Person,
    op: Operation,
) -> None:
    await restrict_person(conn, olaf.id, op)
    await align(conn, op, "Q1", position_type_code="other_position")
    due = start_of(olaf) + timedelta(days=GRACE)
    assert await refresh_person_statuses(conn, due) == (0, 0)
    kept = await get_person(conn, olaf.id)
    assert (kept.status, kept.label) == (RESTRICTED, "Olaf Scholz")

    released = await release_person(conn, olaf.id, due, op)
    assert released.status == REMOVED
    with pytest.raises(InvalidWrite):
        await release_person(conn, olaf.id, due, op)


@pytest.mark.asyncio
async def test_a_suppressed_person_is_slimmed_at_once_and_takes_no_person_writes(
    conn: AsyncConnection,
    olaf: Person,
    account: Account,
    op: Operation,
) -> None:
    suppressed = await suppress_person(conn, olaf.id, op)
    assert (suppressed.status, suppressed.label, suppressed.birth_date) == (
        SUPPRESSED,
        None,
        "1958-06-14",
    )
    assert await person_fact_rows(conn) == 0
    assert not await indexed(conn, olaf)
    with pytest.raises(InvalidWrite) as exc:
        await write_person(conn, "wikidata", "Q10", PersonWrite(label="O"), op)
    assert exc.value.loc == ("path",)
    await hold(conn, op, "T2", "Q2", startDate="2020-12-01")
    assert len(await live_tenure_ids_of_person(conn, olaf.id)) == 2

    await write_person(conn, "zavod", "x", PersonWrite(label="Other"), op)
    with pytest.raises(Conflict):
        await merge_persons(conn, [ref("wikidata", "Q10"), ref("zavod", "x")], op)
    same_as = PersonWrite(same_as=[ref("wikidata", "Q10")])
    with pytest.raises(Conflict):
        await write_person(conn, "zavod", "x", same_as, op)

    released = await release_person(conn, olaf.id, date(2021, 1, 1), op)
    assert released.status == ACTIVE


@pytest.mark.parametrize("decide", [restrict_person, suppress_person])
@pytest.mark.asyncio
async def test_a_decided_person_is_not_deleted(
    conn: AsyncConnection,
    olaf: Person,
    decide: Callable[[AsyncConnection, int, Operation], Awaitable[Person]],
    op: Operation,
) -> None:
    await decide(conn, olaf.id, op)
    with pytest.raises(InvalidWrite):
        await delete_person(conn, olaf.id, op)


@pytest.mark.asyncio
async def test_a_restricted_person_keeps_their_facts_and_their_place_in_reconcile(
    conn: AsyncConnection,
    olaf: Person,
    account: Account,
    op: Operation,
) -> None:
    name = (await read_person(conn, olaf)).facts["name"]
    await restrict_person(conn, olaf.id, op)
    assert await indexed(conn, olaf)
    with pytest.raises(InvalidWrite):
        await retire_facts(conn, op, [f.id for f in name])
    with pytest.raises(InvalidWrite):
        await retire_record_facts(conn, person_table, "wikidata", "Q10", op)
