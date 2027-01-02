from datetime import UTC, datetime
from unittest.mock import patch

import pytest
import pytest_asyncio
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.authz import Authz
from cadre.exc import InvalidWrite, Merged, NotFound
from cadre.logic.account import create_account
from cadre.logic.body import write_body
from cadre.logic.distinct import distinct_pairs, mark_distinct
from cadre.logic.fact import facts_of
from cadre.logic.operation import Operation
from cadre.logic.person import (
    delete_person,
    get_person_by_key,
    merge_persons,
    write_person,
)
from cadre.logic.position import delete_position, get_position_by_key, write_position
from cadre.logic.retire import retire_facts
from cadre.logic.tenure.read import (
    get_tenure,
    get_tenure_by_key,
    list_tenures,
    read_tenure,
)
from cadre.logic.tenure.rules import (
    DATE_FACTS,
    TenureContext,
    compatible_tenures,
    foldable_pairs,
    same_term,
    tenure_ended_on,
    tenure_status_from_dates,
    term_matches,
)
from cadre.logic.tenure.write import (
    delete_tenure,
    fold_duplicate_tenures,
    merge_tenures,
    refresh_tenures,
    write_tenure,
)
from cadre.logic.territory import write_territory
from cadre.model import (
    Account,
    AccountKind,
    Level,
    Rank,
    Status,
    Tenure,
    TenureDates,
    TenureStatus,
    record_table,
    tenure_table,
)
from cadre.shapes.body import BodyWrite
from cadre.shapes.common import RecordRef, SortOrder
from cadre.shapes.fact import FactWrite
from cadre.shapes.person import PersonWrite
from cadre.shapes.position import PositionWrite
from cadre.shapes.tenure import TenureSort, TenureWrite
from cadre.shapes.territory import TerritoryWrite


def ref(namespace: str, key: str) -> RecordRef:
    return RecordRef(namespace=namespace, key=key)


def tenure(person: str, position: str, **kwargs: object) -> TenureWrite:
    data: dict[str, object] = {
        "person": ref("wikidata", person),
        "position": ref("wikidata", position),
    }
    data.update(kwargs)
    return TenureWrite.model_validate(data)


def dated(**dates: str) -> Tenure:
    base = {
        "id": 1,
        "person_namespace": "wikidata",
        "person_key": "Q1",
        "position_namespace": "wikidata",
        "position_key": "Q2",
        "status": "unknown",
        **dict.fromkeys(DATE_FACTS),
        "ended_on": None,
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
        "changed_at": "2026-01-01T00:00:00Z",
    }
    return Tenure.model_validate({**base, **dates})


def dates(**values: str | list[str]) -> dict[str, list[FactWrite]]:
    return {
        prop: [
            FactWrite(value=v) for v in ([value] if isinstance(value, str) else value)
        ]
        for prop, value in values.items()
    }


@pytest_asyncio.fixture
async def ends(conn: AsyncConnection, op: Operation) -> None:
    data = TerritoryWrite(code="de", label="Germany", level=Level.national)
    await write_territory(conn, "rigour", "de", data, op)
    territory = ref("rigour", "de")
    for key, label in [("Q1", "Chancellor"), ("Q2", "Minister of Finance")]:
        position = PositionWrite(label=label, territory=territory)
        await write_position(conn, "wikidata", key, position, op)
    scholz = PersonWrite(label="Olaf Scholz", same_as=[ref("zavod", "scholz")])
    await write_person(conn, "wikidata", "Q10", scholz, op)
    await write_person(conn, "wikidata", "Q11", PersonWrite(label="Friedrich Merz"), op)


@pytest_asyncio.fixture
async def tenures(conn: AsyncConnection, ends: None, op: Operation) -> None:
    for key, data in [
        ("T1", tenure("Q10", "Q1", status="ended")),
        ("T2", tenure("Q11", "Q1", status="current")),
        ("T3", tenure("Q10", "Q2", status="ended")),
        ("T4", tenure("Q11", "Q2")),
    ]:
        await write_tenure(conn, "test", key, data, op)


async def person_id(conn: AsyncConnection, key: str) -> int:
    return (await get_person_by_key(conn, "wikidata", key)).id


async def position_id(conn: AsyncConnection, key: str) -> int:
    return (await get_position_by_key(conn, "wikidata", key)).id


@pytest.mark.asyncio
async def test_write_creates_then_updates_by_key(
    conn: AsyncConnection,
    ends: None,
    account: Account,
    op: Operation,
) -> None:
    data = TenureWrite(
        person=ref("zavod", "scholz"),
        position=ref("wikidata", "Q1"),
        facts=dates(startDate="2021-12-08"),
    )
    created, is_new = await write_tenure(conn, "wikidata", "Q100", data, op)
    assert is_new
    assert (created.person_namespace, created.person_key) == ("zavod", "scholz")
    assert created.status == TenureStatus.unknown and created.start_date == "2021-12-08"
    read = await read_tenure(conn, created)
    assert read.person == ref("zavod", "scholz")
    assert read.person_id == await person_id(conn, "Q10")
    assert read.position == ref("wikidata", "Q1")
    assert read.position_id == await position_id(conn, "Q1")
    assert {(r.namespace, r.key) for r in read.records} == {
        ("wikidata", "Q100"),
        ("ep", str(created.id)),
    }
    ended, is_new = await write_tenure(
        conn, "ep", str(created.id), TenureWrite(facts=dates(endDate="2025-05")), op
    )
    assert not is_new
    assert ended.person_key == "scholz" and ended.start_date == "2021-12-08"
    assert ended.end_date == "2025-05" and ended.status == TenureStatus.ended
    assert await get_tenure(conn, created.id) == ended
    assert await get_tenure_by_key(conn, "wikidata", "Q100") == ended


@pytest.mark.parametrize(
    ("data", "error", "loc"),
    [
        (TenureWrite(position=ref("wikidata", "Q1")), InvalidWrite, "person"),
        (TenureWrite(person=ref("wikidata", "Q10")), InvalidWrite, "position"),
        (tenure("Q1", "Q1"), NotFound, "person"),
        (tenure("Q10", "Q999"), NotFound, "position"),
    ],
    ids=["no person", "no position", "unknown person", "unknown position"],
)
@pytest.mark.asyncio
async def test_ends_name_an_existing_person_and_position(
    conn: AsyncConnection,
    ends: None,
    data: TenureWrite,
    error: type[InvalidWrite | NotFound],
    loc: str,
    op: Operation,
) -> None:
    with pytest.raises(error) as exc:
        await write_tenure(conn, "wikidata", "Q100", data, op)
    assert exc.value.loc == ("body", loc)


NOW = datetime(2026, 6, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    ("picked", "stored", "status"),
    [
        ({}, TenureStatus.unknown, TenureStatus.unknown),
        ({"end_date": "2025"}, TenureStatus.unknown, TenureStatus.ended),
        ({"end_date": "2027-01"}, TenureStatus.unknown, TenureStatus.current),
        ({"end_date": "2026"}, TenureStatus.ended, TenureStatus.current),
        ({"end_date": "2025-12-31"}, TenureStatus.current, TenureStatus.ended),
        ({"term_end": "2026-05"}, TenureStatus.unknown, TenureStatus.ended),
        ({"term_end": "2029"}, TenureStatus.current, TenureStatus.current),
        ({"term_end": "2029"}, TenureStatus.unknown, TenureStatus.unknown),
        (
            {"start_date": "2027", "end_date": "2031"},
            TenureStatus.ended,
            TenureStatus.ended,
        ),
        ({}, TenureStatus.current, TenureStatus.current),
        (
            {"end_date": "2027", "died": "2026-03"},
            TenureStatus.current,
            TenureStatus.ended,
        ),
        (
            {"end_date": "2027", "died": "2030"},
            TenureStatus.unknown,
            TenureStatus.current,
        ),
        (
            {"end_date": "2027", "dissolved": "2026-03"},
            TenureStatus.current,
            TenureStatus.ended,
        ),
        (
            {"end_date": "2027", "dissolved": "2030"},
            TenureStatus.unknown,
            TenureStatus.current,
        ),
        ({"territory_gone": "yes"}, TenureStatus.current, TenureStatus.ended),
    ],
    ids=[
        "no dates",
        "end passed",
        "end to come",
        "ended to current",
        "current to ended",
        "term passed",
        "term runs on, current kept",
        "term runs on, unknown kept",
        "not yet started",
        "never back to unknown",
        "holder died",
        "death to come ignored",
        "position or body dissolved",
        "dissolution to come ignored",
        "territory dissolved on an unknown date",
    ],
)
def test_status_follows_dates_without_falling_back_to_unknown(
    picked: dict[str, str], stored: TenureStatus, status: TenureStatus
) -> None:
    context = TenureContext(
        picked.get("died"), picked.get("dissolved"), "territory_gone" in picked
    )
    found = TenureDates(**{k: v for k, v in picked.items() if k in DATE_FACTS})
    assert tenure_status_from_dates(found, stored, NOW, context) == status


@pytest.mark.parametrize(
    ("picked", "died", "ended_on"),
    [
        ({"end_date": "2025-05-06", "term_end": "2025"}, None, "2025-05-06"),
        ({"term_end": "2025", "declaration_date": "2023-07"}, None, "2025"),
        ({"declaration_date": "2023-07"}, None, "2023-07"),
        ({}, None, None),
        ({"end_date": "2099"}, None, None),
        ({"end_date": "2099", "term_end": "2025"}, None, None),
        ({"end_date": "2025-05-06"}, "2024-01-01", "2024-01-01"),
        ({"end_date": "2025-05-06"}, "2025-12", "2025-05-06"),
        ({}, "2024", "2024"),
        ({"end_date": "2025"}, "2099", "2025"),
        ({"end_date": "2025-05-06", "dissolved": "2024-01-01"}, None, "2024-01-01"),
        ({"end_date": "2025-05-06", "dissolved": "2025-12"}, None, "2025-05-06"),
        ({"dissolved": "2024"}, None, "2024"),
        ({"end_date": "2025", "dissolved": "2099"}, None, "2025"),
        ({"dissolved": "2023"}, "2024", "2023"),
    ],
    ids=[
        "end date first",
        "term end next",
        "declaration last",
        "nothing",
        "future end is null",
        "future end hides a past term end",
        "earlier death wins",
        "later death loses",
        "death alone",
        "death to come ignored",
        "earlier dissolution wins",
        "later dissolution loses",
        "dissolution alone",
        "dissolution to come ignored",
        "dissolution before death",
    ],
)
def test_ended_on_is_the_first_set_end_unless_still_to_come(
    picked: dict[str, str], died: str | None, ended_on: str | None
) -> None:
    context = TenureContext(died, picked.get("dissolved"))
    found = TenureDates(**{k: v for k, v in picked.items() if k in DATE_FACTS})
    assert tenure_ended_on(found, NOW, context) == ended_on


@pytest.mark.parametrize(
    ("resource", "key", "ends_it"),
    [("position", "Q1", True), ("body", "B1", True), ("body", "B0", False)],
    ids=["position", "own body", "parent body"],
)
@pytest.mark.asyncio
async def test_the_dissolution_of_the_position_or_its_own_body_ends_the_tenure(
    conn: AsyncConnection,
    ends: None,
    account: Account,
    resource: str,
    key: str,
    ends_it: bool,
    op: Operation,
) -> None:
    territory = ref("rigour", "de")
    await write_body(
        conn, "test", "B0", BodyWrite(label="Above", territory=territory), op
    )
    below = BodyWrite(label="Own", territory=territory, parent=ref("test", "B0"))
    await write_body(conn, "test", "B1", below, op)
    seated = PositionWrite(body=ref("test", "B1"))
    position, _ = await write_position(conn, "wikidata", "Q1", seated, op)
    data = tenure("Q10", "Q1", facts=dates(endDate="2099"))
    held, _ = await write_tenure(conn, "test", "T1", data, op)
    assert held.status == TenureStatus.current and held.ended_on is None
    facts = dates(dissolutionDate="2025-02")
    if resource == "position":
        await write_position(conn, "wikidata", key, PositionWrite(facts=facts), op)
        resource_id = position.id
    else:
        body, _ = await write_body(conn, "test", key, BodyWrite(facts=facts), op)
        resource_id = body.id
    status = TenureStatus.ended if ends_it else TenureStatus.current
    ended_on = "2025-02" if ends_it else None
    data = tenure("Q11", "Q1", facts=dates(endDate="2099"))
    await write_tenure(conn, "test", "T2", data, op)
    for tenure_key in ("T1", "T2"):
        found = await get_tenure_by_key(conn, "test", tenure_key)
        assert found.status == status and found.ended_on == ended_on
    fact = (await facts_of(conn, resource, resource_id))["dissolutionDate"][0]
    await retire_facts(conn, op, [fact.id])
    for tenure_key in ("T1", "T2"):
        found = await get_tenure_by_key(conn, "test", tenure_key)
        assert found.status == TenureStatus.current and found.ended_on is None


@pytest.mark.parametrize(
    ("dissolved", "dissolution_date", "own_end", "ended_on"),
    [
        ("de-x", "2018-12-31", None, "2018-12-31"),
        ("de-x", "2018-12-31", "2012", "2012"),
        ("de-x", "2018-12-31", "2099", "2018-12-31"),
        ("de-x", None, None, None),
        ("above", "2018-12-31", None, "open"),
    ],
    ids=[
        "no end of its own",
        "ended before",
        "end after the dissolution",
        "unknown date",
        "territory above",
    ],
)
@pytest.mark.asyncio
async def test_the_dissolution_of_the_territory_ends_the_tenure_by_its_date(
    conn: AsyncConnection,
    ends: None,
    account: Account,
    dissolved: str,
    dissolution_date: str | None,
    own_end: str | None,
    ended_on: str | None,
    op: Operation,
) -> None:
    above = ref("rigour", "de")
    for key in ("above", "de-x"):
        place = TerritoryWrite(label=key, level=Level.municipal, parent=above)
        await write_territory(conn, "test", key, place, op)
        above = ref("test", key)
    await write_position(conn, "wikidata", "Q1", PositionWrite(territory=above), op)
    facts = dates(startDate="2010", **({"endDate": own_end} if own_end else {}))
    data = tenure("Q10", "Q1", status="current", facts=facts)
    before, _ = await write_tenure(conn, "test", "T1", data, op)
    gone = TerritoryWrite(status=Status.dissolved, dissolution_date=dissolution_date)
    await write_territory(conn, "test", dissolved, gone, op)
    await write_tenure(conn, "test", "T2", tenure("Q11", "Q1", facts=facts), op)
    if ended_on == "open":
        held = await get_tenure_by_key(conn, "test", "T1")
        assert held.status == TenureStatus.current and held.ended_on is None
        return
    for key in ("T1", "T2"):
        held = await get_tenure_by_key(conn, "test", key)
        assert held.status == TenureStatus.ended and held.ended_on == ended_on
    back = TerritoryWrite(status=Status.active, dissolution_date=None)
    await write_territory(conn, "test", "de-x", back, op)
    assert (await get_tenure_by_key(conn, "test", "T1")).ended_on == before.ended_on


@pytest.mark.parametrize(
    "dead_first", [False, True], ids=["living survives", "dead survives"]
)
@pytest.mark.asyncio
async def test_the_holders_death_ends_the_tenure_from_either_write(
    conn: AsyncConnection,
    ends: None,
    account: Account,
    dead_first: bool,
    op: Operation,
) -> None:
    data = tenure("Q10", "Q1", facts=dates(endDate="2099"))
    written, _ = await write_tenure(conn, "test", "T1", data, op)
    assert written.status == TenureStatus.current and written.ended_on is None
    await conn.commit()
    died = PersonWrite(facts=dates(deathDate="2025-02"))
    await write_person(conn, "wikidata", "Q10", died, op)
    ended = await get_tenure(conn, written.id)
    assert ended.status == TenureStatus.ended and ended.ended_on == "2025-02"
    assert ended.changed_at > written.changed_at
    data = tenure("Q10", "Q2", facts=dates(endDate="2099"))
    created, _ = await write_tenure(conn, "test", "T2", data, op)
    assert created.status == TenureStatus.ended and created.ended_on == "2025-02"
    persons = [
        ("Q12", PersonWrite(label="Dead", facts=dates(deathDate="2024-03"))),
        ("Q13", PersonWrite(label="Living")),
    ]
    for key, person in persons if dead_first else reversed(persons):
        await write_person(conn, "wikidata", key, person, op)
    data = tenure("Q13", "Q1", facts=dates(endDate="2099"))
    living, _ = await write_tenure(conn, "test", "T3", data, op)
    assert living.status == TenureStatus.current and living.ended_on is None
    folded = PersonWrite(same_as=[ref("wikidata", "Q12")])
    await write_person(conn, "wikidata", "Q13", folded, op)
    merged = await get_tenure(conn, living.id)
    assert merged.status == TenureStatus.ended and merged.ended_on == "2024-03"


@pytest.mark.asyncio
async def test_sweep_moves_ended_on_and_status_as_the_clock_passes(
    conn: AsyncConnection,
    ends: None,
    account: Account,
    op: Operation,
) -> None:
    for key, person, end in [("T1", "Q10", "2099"), ("T2", "Q11", "2150")]:
        data = tenure(person, "Q1", facts=dates(endDate=end))
        await write_tenure(conn, "test", key, data, op)
    data = tenure("Q11", "Q2", facts=dates(endDate="2150"))
    await write_tenure(conn, "test", "T3", data, op)
    await write_tenure(conn, "test", "T4", tenure("Q10", "Q2", status="ended"), op)
    await conn.commit()
    before = await get_tenure_by_key(conn, "test", "T1")
    assert before.status == TenureStatus.current and before.ended_on is None
    now = datetime(2100, 1, 1, tzinfo=UTC)
    assert await refresh_tenures(conn, now) == 1
    after = await get_tenure_by_key(conn, "test", "T1")
    assert after.status == TenureStatus.ended and after.ended_on == "2099"
    assert after.changed_at > before.changed_at
    assert (await get_tenure_by_key(conn, "test", "T2")).status == TenureStatus.current
    died = PersonWrite(facts=dates(deathDate="2099"))
    await write_person(conn, "wikidata", "Q11", died, op)
    assert (await get_tenure_by_key(conn, "test", "T2")).ended_on is None
    assert await refresh_tenures(conn, now) == 2
    for key, ended_on in [("T2", "2099"), ("T3", "2099"), ("T4", None)]:
        swept = await get_tenure_by_key(conn, "test", key)
        assert swept.status == TenureStatus.ended and swept.ended_on == ended_on
    assert await refresh_tenures(conn, now) == 0
    dissolved = PositionWrite(facts=dates(dissolutionDate="2098"))
    await write_position(conn, "wikidata", "Q2", dissolved, op)
    assert (await get_tenure_by_key(conn, "test", "T3")).ended_on is None
    assert await refresh_tenures(conn, now) == 2
    for key in ("T3", "T4"):
        assert (await get_tenure_by_key(conn, "test", key)).ended_on == "2098"


@pytest.mark.asyncio
async def test_date_columns_are_picked_from_facts(
    conn: AsyncConnection,
    ends: None,
    account: Account,
    op: Operation,
) -> None:
    facts = dates(
        startDate=["2021", "2021-12-08", "2019-05"],
        endDate=["2025", "2025-05-06"],
        periodStart="2021-10",
        periodEnd="2025",
        declarationDate=["2022", "2023-07"],
    )
    facts["endDate"].append(FactWrite(value="2030", rank=Rank.deprecated))
    created, _ = await write_tenure(
        conn, "test", "T1", tenure("Q10", "Q1", facts=facts), op
    )
    assert (created.start_date, created.end_date) == ("2019-05", "2025-05-06")
    assert (created.term_start, created.term_end) == ("2021-10", "2025")
    assert created.declaration_date == "2023-07"
    assert created.ended_on == "2025-05-06"
    assert created.status == TenureStatus.ended
    await conn.commit()

    end = next(
        f
        for f in (await facts_of(conn, "tenure", created.id))["endDate"]
        if f.value == "2025-05-06"
    )
    await retire_facts(conn, op, [end.id])
    repicked = await get_tenure(conn, created.id)
    assert repicked.end_date == "2025" and repicked.changed_at > created.changed_at
    assert repicked.ended_on == "2025"

    deprecated = {"endDate": [FactWrite(value="2025", rank=Rank.deprecated)]}
    resent, _ = await write_tenure(
        conn, "test", "T1", tenure("Q10", "Q1", facts=deprecated), op
    )
    assert resent.end_date is None and resent.ended_on == "2025"


@pytest.mark.parametrize("then", ["nothing", "resend", "retire", "merge"])
@pytest.mark.asyncio
async def test_a_deprecated_value_is_never_picked_whoever_wrote_it(
    conn: AsyncConnection, ends: None, op: Operation, then: str
) -> None:
    """Only the author of the verdict lifts it, by sending the value as true again."""
    sent = tenure("Q10", "Q1", facts=dates(startDate="2004-12-14", role="Chair"))
    first, _ = await write_tenure(conn, "test", "T1", sent, op)
    roles = ["data-viewer", "data-editor"]
    other, _ = await create_account(conn, AccountKind.user, "other", None, roles)
    reviewer = Operation(other, Authz(other), "test")
    verdict = dates(startDate=["2004-12-14", "2014-12-14"])
    verdict["startDate"][0].rank = Rank.deprecated
    data = tenure("Q10", "Q1", facts=verdict)
    await write_tenure(conn, "test", "T1", data, reviewer)
    if then == "resend":
        await write_tenure(conn, "test", "T1", sent, op)
    elif then == "retire":
        (role,) = (await facts_of(conn, "tenure", first.id))["role"]
        await retire_facts(conn, op, [role.id])
    elif then == "merge":
        await write_tenure(conn, "test", "T2", tenure("Q10", "Q1"), op)
        await merge_tenures(conn, [ref("test", "T1"), ref("test", "T2")], op)
    assert (await get_tenure(conn, first.id)).start_date == "2014-12-14"

    lifted = tenure("Q10", "Q1", facts=dates(startDate="2004-12-14"))
    again, _ = await write_tenure(conn, "test", "T1", lifted, reviewer)
    assert again.start_date == "2004-12-14"


@pytest.mark.parametrize(
    ("key", "same_as"),
    [("T1", []), ("T2", [ref("test", "T1")]), ("T0", [ref("test", "T1")])],
    ids=["same record", "another record", "merge into an older current tenure"],
)
@pytest.mark.asyncio
async def test_a_stated_end_outlasts_a_status_sent_later(
    conn: AsyncConnection,
    ends: None,
    op: Operation,
    key: str,
    same_as: list[RecordRef],
) -> None:
    current = tenure("Q10", "Q1", status="current")
    await write_tenure(conn, "test", "T0", current, op)
    stated = tenure("Q10", "Q1", status="current", facts=dates(status="ended"))
    ended, _ = await write_tenure(conn, "test", "T1", stated, op)
    assert ended.status == TenureStatus.ended
    sent = tenure("Q10", "Q1", status="current", same_as=same_as)
    resent, _ = await write_tenure(conn, "test", key, sent, op)
    assert resent.status == TenureStatus.ended


@pytest.mark.parametrize("value", ["current", "unknown", "Ended"])
@pytest.mark.asyncio
async def test_a_status_fact_only_states_an_end(
    conn: AsyncConnection, ends: None, op: Operation, value: str
) -> None:
    with pytest.raises(InvalidWrite) as refused:
        data = tenure("Q10", "Q1", facts=dates(status=value))
        await write_tenure(conn, "test", "T1", data, op)
    assert refused.value.loc == ("body", "facts", "status", 0)


@pytest.mark.parametrize(
    ("a", "b", "compatible"),
    [
        ({"start_date": "2021-12"}, {"term_start": "2021-12-08"}, True),
        ({"start_date": "2021"}, {"start_date": "2018"}, False),
        ({"term_end": "2025"}, {"term_end": "2024-12"}, False),
        ({"declaration_date": "2021"}, {"declaration_date": "2023"}, True),
    ],
    ids=[
        "other field",
        "start contradicts",
        "term end contradicts",
        "declaration is free",
    ],
)
def test_dates_are_compatible_unless_they_contradict(
    a: dict[str, str], b: dict[str, str], compatible: bool
) -> None:
    assert compatible_tenures(dated(**a), dated(**b)) is compatible
    assert compatible_tenures(dated(**b), dated(**a)) is compatible


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        (
            {"start_date": "2021-12-08", "end_date": "2025-05-06"},
            {"start_date": "2021-12", "end_date": "2025-05"},
            True,
        ),
        (
            {"start_date": "2021-12"},
            {"start_date": "2021-12-08", "end_date": "2025-05"},
            True,
        ),
        (
            {"end_date": "2025-05"},
            {"start_date": "2021-12", "end_date": "2025-05-06"},
            True,
        ),
        ({"start_date": "2021-12"}, {"term_start": "2021-12-08"}, True),
        (
            {"start_date": "2023-02", "term_start": "2021-04"},
            {"start_date": "2021-04"},
            False,
        ),
        ({"start_date": "2021"}, {"start_date": "2021-12"}, False),
        (
            {"start_date": "2021-12", "end_date": "2025"},
            {"start_date": "2021-12", "end_date": "2025-05"},
            True,
        ),
        (
            {"start_date": "2018", "end_date": "2020"},
            {"start_date": "2018-04-26", "end_date": "2020-04-08"},
            True,
        ),
        (
            {"start_date": "2018", "end_date": "2018"},
            {"start_date": "2018", "end_date": "2018"},
            True,
        ),
        (
            {"start_date": "2014", "end_date": "2018"},
            {"term_start": "2014-01", "term_end": "2018-05"},
            True,
        ),
        (
            {"start_date": "2021-12-08", "end_date": "2025-05"},
            {"term_start": "2021-12-01", "term_end": "2025-05"},
            True,
        ),
        (
            {"start_date": "2018-03", "end_date": "2018"},
            {"start_date": "2018-07", "end_date": "2018"},
            False,
        ),
        (
            {"start_date": "2021-12", "end_date": "2024"},
            {"start_date": "2021-12", "end_date": "2025-05"},
            False,
        ),
        ({}, {"start_date": "2021-12"}, False),
        (
            {"start_date": "2021-12", "declaration_date": "2022"},
            {"start_date": "2021-12", "declaration_date": "2023"},
            True,
        ),
    ],
    ids=[
        "both dates at the month",
        "start agrees, one end missing",
        "end agrees, one start missing",
        "start date against term start",
        "same-named contradiction blocks a cross match",
        "a year alone is not enough",
        "same start and an end in the same year",
        "years against days",
        "years only, within one year",
        "own dates against term dates, to the year",
        "own dates against term dates, days apart",
        "months of one year contradict",
        "ends contradict",
        "no dates",
        "declaration is free",
    ],
)
def test_same_term_needs_both_ends_to_fit_or_one_to_agree_at_the_month(
    a: dict[str, str], b: dict[str, str], same: bool
) -> None:
    assert same_term(dated(**a), dated(**b)) is same
    assert same_term(dated(**b), dated(**a)) is same


@pytest.mark.asyncio
async def test_write_folds_a_new_key_into_its_one_match(
    conn: AsyncConnection,
    ends: None,
    account: Account,
    op: Operation,
) -> None:
    data = tenure("Q10", "Q1", facts=dates(startDate="2021-12-08", endDate="2025-05"))
    first, _ = await write_tenure(conn, "test", "T1", data, op)
    data = TenureWrite(
        person=ref("zavod", "scholz"),
        position=ref("wikidata", "Q1"),
        facts=dates(startDate="2021-12"),
    )
    fold = Operation(op.account, op.authz, "test")
    folded, is_new = await write_tenure(conn, "wikidata", "Q100", data, fold)
    assert not is_new and folded.id == first.id
    (moved,) = [m for m in fold.moved if m.key == "Q100"]
    assert moved.to_id == first.id
    assert fold.touched == {("tenure", str(first.id)), ("tenure", str(moved.from_id))}
    assert folded.start_date == "2021-12-08" and folded.end_date == "2025-05"
    read = await read_tenure(conn, folded)
    assert {(r.namespace, r.key) for r in read.records} >= {
        ("test", "T1"),
        ("wikidata", "Q100"),
    }
    assert await get_tenure_by_key(conn, "wikidata", "Q100") == folded
    data = tenure("Q10", "Q1", facts=dates(startDate="2018-03"))
    other, is_new = await write_tenure(conn, "test", "T2", data, op)
    assert is_new and other.id != first.id

    ambiguous = [
        ("A", dates(startDate="2021-12", endDate="2025-05")),
        ("B", dates(startDate="2021-12", endDate="2025-07")),
        ("C", dates(startDate="2021-12")),
    ]
    ids = set()
    for key, facts in ambiguous:
        written, is_new = await write_tenure(
            conn, "test", key, tenure("Q11", "Q1", facts=facts), op
        )
        assert is_new
        ids.add(written.id)
    assert len(ids) == 3


def test_only_mutual_sole_matches_fold() -> None:
    a, b, c = [
        dated(start_date="2020-03").model_copy(update={"id": i}) for i in range(1, 4)
    ]
    matches = term_matches([a, b, c])
    assert matches == [(a, b), (a, c), (b, c)]
    assert not foldable_pairs(matches, set())
    apart = {frozenset((1, 3)), frozenset((2, 3))}
    assert foldable_pairs(matches, apart) == [(a, b)]


@pytest.mark.asyncio
async def test_sweep_checks_distinctions_once_per_candidate_batch(
    conn: AsyncConnection, ends: None, op: Operation, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("cadre.logic.tenure.write.SWEEP_BATCH", 2)
    for person in ("Q10", "Q11"):
        for position in ("Q1", "Q2"):
            for year in ("2010", "2014"):
                key = person + position + year
                data = tenure(person, position, facts=dates(startDate=year + "-01"))
                await write_tenure(conn, "test", key, data, op)
                if person == "Q10":
                    await write_tenure(
                        conn, "test", key + "b", tenure(person, position), op
                    )
                    await write_tenure(conn, "test", key + "b", data, op)
    with patch(
        "cadre.logic.tenure.write.distinct_pairs", wraps=distinct_pairs
    ) as checks:
        assert await fold_duplicate_tenures(conn) == 4
        # One shared lookup and one refresh after the first fold of each group.
        assert checks.await_count == 3
        checks.reset_mock()
        assert await fold_duplicate_tenures(conn) == 0
        checks.assert_not_awaited()


@pytest.mark.asyncio
async def test_sweep_respects_a_distinction_inherited_from_a_merge(
    conn: AsyncConnection, ends: None, op: Operation
) -> None:
    data = tenure("Q10", "Q1", facts=dates(startDate="2010-01"))
    await write_tenure(conn, "test", "a", data, op)
    other, _ = await write_tenure(conn, "test", "b", tenure("Q10", "Q1"), op)
    third, _ = await write_tenure(conn, "test", "c", tenure("Q10", "Q1"), op)
    await mark_distinct(conn, "tenure", other.id, third.id)
    await merge_tenures(conn, [ref("test", "a"), ref("test", "b")], op)
    await write_tenure(conn, "test", "c", data, op)
    assert await fold_duplicate_tenures(conn) == 0


@pytest.mark.asyncio
async def test_sweep_folds_the_duplicates_of_a_pair(
    conn: AsyncConnection,
    ends: None,
    account: Account,
    op: Operation,
) -> None:
    await write_person(conn, "wikidata", "Q12", PersonWrite(label="O. Scholz"), op)
    data = tenure("Q10", "Q1", facts=dates(startDate="2021-12"))
    first, _ = await write_tenure(conn, "test", "T1", data, op)
    data = tenure("Q12", "Q1", facts=dates(startDate="2021-12-08", endDate="2025-05"))
    second, is_new = await write_tenure(conn, "test", "T2", data, op)
    assert is_new
    for key, facts in [
        ("A", dates(startDate="2021-12", endDate="2025-05")),
        ("B", dates(startDate="2021-12", endDate="2025-07")),
        ("C", dates(startDate="2021-12")),
    ]:
        await write_tenure(conn, "test", key, tenure("Q11", "Q1", facts=facts), op)
    assert await fold_duplicate_tenures(conn) == 0

    await merge_persons(conn, [ref("wikidata", "Q10"), ref("wikidata", "Q12")], op)
    assert await fold_duplicate_tenures(conn) == 1
    survivor = await get_tenure_by_key(conn, "test", "T2")
    assert survivor.id == first.id
    assert survivor.end_date == "2025-05" and survivor.status == TenureStatus.ended
    with pytest.raises(Merged) as info:
        await get_tenure(conn, second.id)
    assert info.value.survivor_id == first.id
    merz = await person_id(conn, "Q11")
    results, _ = await list_tenures(conn, 10, 0, persons=[merz])
    assert len(results) == 3
    assert await fold_duplicate_tenures(conn) == 0


@pytest.mark.parametrize(
    ("persons", "positions", "statuses", "expected"),
    [
        (None, None, None, ["T1", "T2", "T3", "T4"]),
        (["Q10"], None, None, ["T1", "T3"]),
        (["Q10", "Q11"], ["Q2"], None, ["T3", "T4"]),
        (None, ["Q1"], [TenureStatus.current], ["T2"]),
        (None, None, [TenureStatus.ended, TenureStatus.unknown], ["T1", "T3", "T4"]),
        (["Q11"], None, [TenureStatus.ended], []),
    ],
)
@pytest.mark.asyncio
async def test_list_filters_by_person_position_and_status(
    conn: AsyncConnection,
    tenures: None,
    persons: list[str] | None,
    positions: list[str] | None,
    statuses: list[TenureStatus] | None,
    expected: list[str],
) -> None:
    person_ids = None
    if persons is not None:
        person_ids = [await person_id(conn, p) for p in persons]
    position_ids = None
    if positions is not None:
        position_ids = [await position_id(conn, p) for p in positions]
    results, total = await list_tenures(
        conn, 10, 0, persons=person_ids, positions=position_ids, statuses=statuses
    )
    ids = [(await get_tenure_by_key(conn, "test", k)).id for k in expected]
    assert [t.id for t in results] == ids
    assert total == len(expected)


@pytest.mark.parametrize(
    ("sort", "order", "expected"),
    [
        (None, SortOrder.asc, ["T1", "T2", "T3", "T4"]),
        (TenureSort.start, SortOrder.desc, ["T2", "T3", "T1", "T4"]),
        (TenureSort.start, SortOrder.asc, ["T1", "T3", "T2", "T4"]),
        (TenureSort.end, SortOrder.desc, ["T2", "T1", "T4", "T3"]),
        (TenureSort.end, SortOrder.asc, ["T3", "T4", "T1", "T2"]),
        (TenureSort.person, SortOrder.asc, ["T2", "T4", "T3", "T1"]),
        (TenureSort.person, SortOrder.desc, ["T3", "T1", "T2", "T4"]),
        (TenureSort.position, SortOrder.asc, ["T2", "T1", "T3", "T4"]),
        (TenureSort.position, SortOrder.desc, ["T3", "T4", "T2", "T1"]),
    ],
)
@pytest.mark.asyncio
async def test_list_reads_in_the_chosen_order(
    conn: AsyncConnection,
    tenures: None,
    sort: TenureSort | None,
    order: SortOrder,
    expected: list[str],
) -> None:
    for key, values in [
        ("T1", {"start_date": "2021-12", "end_date": "2025-05"}),
        ("T2", {"start_date": "2025-05"}),
        ("T3", {"term_start": "2022-01", "end_date": "2023"}),
        ("T4", {"term_end": "2024"}),
    ]:
        row = await get_tenure_by_key(conn, "test", key)
        stmt = update(tenure_table).where(tenure_table.c.id == row.id)
        await conn.execute(stmt.values(**values))
    results, _ = await list_tenures(conn, 10, 0, sort=sort, order=order)
    ids = [(await get_tenure_by_key(conn, "test", k)).id for k in expected]
    assert [t.id for t in results] == ids


@pytest.mark.asyncio
async def test_ends_follow_their_records(
    conn: AsyncConnection, ends: None, op: Operation
) -> None:
    data = TenureWrite(person=ref("zavod", "scholz"), position=ref("wikidata", "Q1"))
    created, _ = await write_tenure(conn, "test", "T1", data, op)
    merz = await person_id(conn, "Q11")
    await conn.execute(
        update(record_table)
        .where(record_table.c.resource == "person", record_table.c.key == "scholz")
        .values(resource_id=merz)
    )
    assert (await read_tenure(conn, created)).person_id == merz
    results, _ = await list_tenures(conn, 10, 0, persons=[merz])
    assert [t.id for t in results] == [created.id]


@pytest.mark.asyncio
async def test_ends_are_not_deleted_while_a_tenure_names_them(
    conn: AsyncConnection,
    tenures: None,
    op: Operation,
) -> None:
    scholz = await person_id(conn, "Q10")
    chancellor = await position_id(conn, "Q1")
    for delete_end, end_id in [
        (delete_person, scholz),
        (delete_position, chancellor),
    ]:
        with pytest.raises(InvalidWrite):
            await delete_end(conn, end_id, op)
    for key in ("T1", "T3"):
        await delete_tenure(conn, (await get_tenure_by_key(conn, "test", key)).id, op)
    await delete_person(conn, scholz, op)
    with pytest.raises(NotFound):
        await get_tenure_by_key(conn, "test", "T1")
    with pytest.raises(InvalidWrite):
        await delete_position(conn, chancellor, op)


@pytest.mark.parametrize(
    ("dates", "died", "expected"),
    [
        ({"term_start": "2017-10-31", "start_date": "2017-11"}, None, "2021-10"),
        ({"term_start": "2017-11", "start_date": "2017-10"}, None, None),
        ({"term_start": "2017", "start_date": "2017-10"}, None, None),
        ({"start_date": "2017-10"}, None, "2021-10"),
        ({"start_date": "2017"}, None, None),
        ({"start_date": "2017-10", "declaration_date": "2019"}, None, "2021-10"),
        ({"start_date": "2017-10", "declaration_date": "2022"}, None, "2022"),
        ({"start_date": "2018-01", "declaration_date": "2021-01"}, None, "2021"),
        (
            {"start_date": "2018-01", "declaration_date": "2022-01-01"},
            None,
            "2022-01-01",
        ),
        ({"start_date": "2017-10", "end_date": "2020"}, None, "2020"),
        ({"start_date": "2017-10", "term_end": "2020"}, None, "2020"),
        ({"start_date": "2017-10"}, "2019", "2019"),
        ({"start_date": "2025-01", "declaration_date": "2025"}, None, None),
    ],
)
def test_calendar_dates_only_open_ends_by_the_preferred_start_month(
    dates: dict[str, str], died: str | None, expected: str | None
) -> None:
    calendar = {"2017-10": "2021-10", "2018-01": "2021", "2025-01": "2099"}
    context = TenureContext(died, calendar=calendar)
    assert tenure_ended_on(TenureDates(**dates), NOW, context) == expected
