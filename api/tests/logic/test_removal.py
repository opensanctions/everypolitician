from collections.abc import Awaitable, Callable
from datetime import date, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, InvalidWrite
from cadre.logic import removal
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
from cadre.model import (
    Account,
    Level,
    Person,
    PersonStatus,
    Scope,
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

ACTIVE, GRACE, LAPSED, RESTRICTED, SUPPRESSED = PersonStatus
# The chancellor's tenure ends on 2020-05-03 and is retained for ten days.
HELD = date(2020, 5, 10)
GRACE_STARTS = date(2020, 5, 14)
GRACE_ENDS = date(2020, 11, 13)


@pytest.fixture(autouse=True)
def lapse(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(removal, "LAPSE", True)


def ref(namespace: str, key: str) -> RecordRef:
    return RecordRef(namespace=namespace, key=key)


def facts(**props: str) -> dict[str, list[FactWrite]]:
    return {prop: [FactWrite(value=value)] for prop, value in props.items()}


@pytest_asyncio.fixture
async def olaf(conn: AsyncConnection, seeded: None, op: Operation) -> Person:
    """A person whose one tenure as chancellor ended on 2020-05-03."""
    de = TerritoryWrite(code="de", label="Germany", level=Level.national)
    await write_territory(conn, "rigour", "de", de, op)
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


@pytest.mark.parametrize(
    ("as_of", "status"),
    [(HELD, ACTIVE), (GRACE_STARTS, GRACE), (GRACE_ENDS, LAPSED)],
    ids=["retained", "past retention", "past the grace period"],
)
@pytest.mark.asyncio
async def test_the_sweep_sets_the_status_exposure_gives(
    conn: AsyncConnection,
    olaf: Person,
    op: Operation,
    as_of: date,
    status: PersonStatus,
) -> None:
    data = PersonWrite(facts=facts(name="Angela Merkel"))
    angela, _ = await write_person(conn, "wikidata", "Q11", data, op)
    held = TenureWrite(
        person=ref("wikidata", "Q11"),
        position=ref("wikidata", "Q2"),
        facts=facts(startDate="2005-11-22"),
    )
    await write_tenure(conn, "test", "T3", held, op)

    await refresh_person_statuses(conn, as_of)
    assert (await get_person(conn, olaf.id)).status == status
    assert (await get_person(conn, angela.id)).status == ACTIVE


@pytest.mark.parametrize("death", [None, "1900"], ids=["unretained", "discarded"])
@pytest.mark.asyncio
async def test_with_lapse_off_only_a_discarded_person_leaves_grace(
    conn: AsyncConnection,
    olaf: Person,
    op: Operation,
    monkeypatch: pytest.MonkeyPatch,
    death: str | None,
) -> None:
    monkeypatch.setattr(removal, "LAPSE", False)
    if death:
        update = PersonWrite(facts=facts(deathDate=death))
        await write_person(conn, "wikidata", "Q10", update, op)
    await refresh_person_statuses(conn, GRACE_ENDS + timedelta(days=3650))
    kept = await get_person(conn, olaf.id)
    assert kept.status == (LAPSED if death else GRACE)
    assert (kept.label is None) == bool(death)
    assert (await person_fact_rows(conn) == 0) == bool(death)


@pytest.mark.asyncio
async def test_grace_expiry_slims_a_person_to_records_and_tenures(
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

    assert await refresh_person_statuses(conn, GRACE_ENDS.replace(day=12)) == (0, 0)
    kept = await get_person(conn, olaf.id)
    assert kept.status == GRACE and await indexed(conn, kept)
    assert kept.label == "Olaf Scholz" and await person_fact_rows(conn) > 0

    assert await refresh_person_statuses(conn, GRACE_ENDS) == (1, 1)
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
    assert await refresh_person_statuses(conn, GRACE_ENDS) == (0, 1)
    assert await person_fact_rows(conn) == 0


@pytest.mark.asyncio
async def test_a_new_office_makes_a_slimmed_person_active_again(
    conn: AsyncConnection,
    olaf: Person,
    account: Account,
    op: Operation,
) -> None:
    await refresh_person_statuses(conn, GRACE_ENDS)
    await hold(conn, op, "T2", "Q2", startDate="2020-12-01")
    await refresh_person_statuses(conn, date(2021, 1, 1))
    await repick_persons(conn)
    back = await get_person(conn, olaf.id)
    assert (back.status, back.label, back.birth_date) == (ACTIVE, None, "1958-06-14")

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
    assert await refresh_person_statuses(conn, GRACE_ENDS) == (0, 0)
    kept = await get_person(conn, olaf.id)
    assert (kept.status, kept.label) == (RESTRICTED, "Olaf Scholz")

    released = await release_person(conn, olaf.id, GRACE_ENDS, op)
    assert released.status == LAPSED
    with pytest.raises(InvalidWrite):
        await release_person(conn, olaf.id, GRACE_ENDS, op)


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
async def test_a_restricted_person_keeps_their_facts(
    conn: AsyncConnection,
    olaf: Person,
    account: Account,
    op: Operation,
) -> None:
    name = (await read_person(conn, olaf)).facts["name"]
    await restrict_person(conn, olaf.id, op)
    with pytest.raises(InvalidWrite):
        await retire_facts(conn, op, [f.id for f in name])
    with pytest.raises(InvalidWrite):
        await retire_record_facts(conn, person_table, "wikidata", "Q10", op)


@pytest.mark.asyncio
async def test_an_unaligned_office_keeps_its_holder_in_grace_until_alignment(
    conn: AsyncConnection, olaf: Person, op: Operation
) -> None:
    office = PositionWrite(label="Chair", territory=ref("rigour", "de"))
    await write_position(conn, "wikidata", "Q3", office, op)
    person, _ = await write_person(
        conn, "wikidata", "Q11", PersonWrite(label="Bruna"), op
    )
    assert person.status == GRACE
    tenure = TenureWrite(
        person=ref("wikidata", "Q11"),
        position=ref("wikidata", "Q3"),
        facts=facts(startDate="2025-02-17"),
    )
    await write_tenure(conn, "test", "T2", tenure, op)
    today = person.created_at.date()
    await refresh_person_statuses(conn, today)
    assert (await get_person(conn, person.id)).status == GRACE
    assert await indexed(conn, person)

    alignment = PositionWrite(position_type_code="government.head")
    await write_position(conn, "wikidata", "Q3", alignment, op)
    await refresh_person_statuses(conn, today)
    assert (await get_person(conn, person.id)).status == ACTIVE


@pytest.mark.asyncio
@pytest.mark.parametrize("discard", [None, "minor", "aged", "dead"])
async def test_creation_starts_the_clock_even_when_a_discard_skips_grace(
    conn: AsyncConnection, op: Operation, discard: str | None
) -> None:
    data = PersonWrite(facts=facts(name="Example"))
    person, _ = await write_person(conn, "wikidata", "Q10", data, op)
    start = person.created_at.date()
    if discard:
        dates = {
            "minor": {"birthDate": str(start.year - 5)},
            "aged": {"birthDate": "1800"},
            "dead": {"deathDate": "1900"},
        }
        update = PersonWrite(facts=facts(**dates[discard]))
        await write_person(conn, "wikidata", "Q10", update, op)
    await refresh_person_statuses(conn, start + timedelta(days=182))
    kept = await get_person(conn, person.id)
    assert kept.status == (LAPSED if discard else GRACE)
    assert kept.label == "Example" and await person_fact_rows(conn)
    assert await indexed(conn, person) == (discard is None)

    await write_person(conn, "wikidata", "Q10", data, op)
    await refresh_person_statuses(conn, start + timedelta(days=183))
    slim = await get_person(conn, person.id)
    assert slim.status == LAPSED and slim.label is None
    assert not await indexed(conn, person)
    assert await person_fact_rows(conn) == 0
