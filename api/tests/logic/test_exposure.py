from datetime import UTC, date, datetime

import pytest
from cachetools import TTLCache
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic import policy
from cadre.logic import territory as territory_logic
from cadre.logic.body import get_body_by_key, write_body
from cadre.logic.exposure import (
    discard_reason,
    fold_regimes,
    person_exposure,
    person_exposures,
    position_exposure,
    position_topics,
    rule_covers,
    rules_for_position,
    tenure_exposure,
    tenure_windows,
)
from cadre.logic.operation import Operation
from cadre.logic.person import get_person_by_key, write_person
from cadre.logic.policy import Policy, current_policy
from cadre.logic.position import get_position_by_key, write_position
from cadre.logic.regime import write_rule
from cadre.logic.tenure.read import get_tenure_by_key
from cadre.logic.tenure.write import write_tenure
from cadre.logic.territory import (
    cached_chain,
    get_territory_by_key,
    write_territory,
)
from cadre.logic.types import write_body_type, write_position_type
from cadre.model import (
    Account,
    Level,
    Rule,
    Scope,
    Status,
    Tenure,
    TenureStatus,
    Territory,
    tenure_table,
)
from cadre.shapes.body import BodyWrite
from cadre.shapes.common import RecordRef
from cadre.shapes.exposure import Discard, RuleWindow, WindowState
from cadre.shapes.fact import FactWrite
from cadre.shapes.person import PersonWrite
from cadre.shapes.position import PositionWrite
from cadre.shapes.regime import RuleLink, RuleWrite
from cadre.shapes.tenure import TenureWrite
from cadre.shapes.territory import TerritoryWrite
from cadre.shapes.types import BodyTypeWrite, PositionTypeWrite

STAMP = datetime(2026, 1, 1, tzinfo=UTC)
EU, DE, BERLIN, FR, US, UN, AX = 1, 2, 3, 4, 5, 6, 7
EXPOSED, FORMER, LAPSED = WindowState


def territory(
    id: int, level: Level, population: int | None = None, code: str | None = None
) -> Territory:
    return Territory(
        id=id,
        code=code,
        label=str(id),
        level=level,
        is_country=False,
        parent_id=None,
        status=Status.active,
        dissolution_date=None,
        population=population,
        created_at=STAMP,
        updated_at=STAMP,
        changed_at=STAMP,
    )


def rule(
    levels: list[Level] | None = None,
    scope: Scope = Scope.any,
    min_population: int | None = None,
    code: str = "R",
    regime: str = "X",
    minimum: int | None = None,
    maximum: int | None = None,
) -> Rule:
    return Rule(
        code=code,
        regime_code=regime,
        label=code,
        citation=None,
        quote=None,
        levels=levels or [Level.national],
        min_population=min_population,
        after_office_minimum=minimum,
        after_office_maximum=maximum,
        scope=scope,
        created_at=STAMP,
        updated_at=STAMP,
        changed_at=STAMP,
    )


def tenure(start: str | None = None, ended_on: str | None = None) -> Tenure:
    return Tenure(
        id=1,
        person_namespace="wikidata",
        person_key="Q1",
        position_namespace="wikidata",
        position_key="Q2",
        start_date=start,
        end_date=None,
        term_start=None,
        term_end=None,
        declaration_date=None,
        ended_on=ended_on,
        status=TenureStatus.unknown,
        created_at=STAMP,
        updated_at=STAMP,
        changed_at=STAMP,
    )


def day(value: str | None) -> date | None:
    return None if value is None else date.fromisoformat(value)


def window(
    regime: str,
    state: WindowState,
    exposed_until: date | None = None,
    former_until: date | None = None,
) -> RuleWindow:
    return RuleWindow(
        rule=f"{regime}-1",
        regime=regime,
        state=state,
        exposed_until=exposed_until,
        former_until=former_until,
    )


EU_ISSUER = territory(EU, Level.supranational, code="eu")
DE_ISSUER = territory(DE, Level.national, code="de")
GERMANY = [territory(DE, Level.national, code="de"), EU_ISSUER]
BIG_CITY = [territory(BERLIN, Level.municipal, 3_500_000), *GERMANY]
TOWN = [territory(BERLIN, Level.municipal, 20_000), *GERMANY]
UNCOUNTED = [territory(BERLIN, Level.municipal), *GERMANY]
FRANCE = [territory(FR, Level.national, code="fr")]
ALAND = [territory(AX, Level.national, code="ax")]
AMERICA = [territory(US, Level.national, code="us")]
IO = [territory(UN, Level.international)]


@pytest.mark.parametrize(
    ("rule", "issuer", "chain", "covers"),
    [
        (rule([Level.national]), EU_ISSUER, GERMANY, True),
        (rule([Level.regional]), EU_ISSUER, GERMANY, False),
        (rule([Level.municipal], min_population=1_000_000), EU_ISSUER, BIG_CITY, True),
        (rule([Level.municipal], min_population=1_000_000), EU_ISSUER, TOWN, False),
        (
            rule([Level.municipal], min_population=1_000_000),
            EU_ISSUER,
            UNCOUNTED,
            False,
        ),
        (rule([Level.municipal]), EU_ISSUER, UNCOUNTED, True),
        (rule(scope=Scope.domestic), EU_ISSUER, GERMANY, True),
        (rule(scope=Scope.domestic), DE_ISSUER, GERMANY, True),
        (rule(scope=Scope.domestic), EU_ISSUER, FRANCE, True),
        (rule(scope=Scope.domestic), EU_ISSUER, ALAND, True),
        (rule(scope=Scope.domestic), EU_ISSUER, AMERICA, False),
        (rule(scope=Scope.foreign), EU_ISSUER, AMERICA, True),
        (rule(scope=Scope.foreign), EU_ISSUER, GERMANY, False),
        (rule(scope=Scope.foreign), EU_ISSUER, FRANCE, False),
        (rule([Level.international], Scope.io), EU_ISSUER, IO, True),
        (rule(scope=Scope.io), EU_ISSUER, GERMANY, False),
    ],
    ids=[
        "level listed",
        "level not listed",
        "population reached",
        "population below",
        "population unknown fails a minimum",
        "no minimum ignores population",
        "domestic within the issuer",
        "domestic is the issuer",
        "domestic by membership",
        "domestic by a member's autonomous territory",
        "domestic outside",
        "foreign outside",
        "foreign within",
        "foreign excludes a member",
        "io by level",
        "io is not national",
    ],
)
def test_a_rule_covers_a_territory_by_level_population_and_scope(
    rule: Rule, issuer: Territory, chain: list[Territory], covers: bool
) -> None:
    assert rule_covers(rule, issuer, chain) is covers


@pytest.mark.parametrize(
    ("minimum", "maximum", "start", "ended_on", "as_of", "expected"),
    [
        (
            0,
            0,
            None,
            "2020-05-03",
            date(2020, 5, 3),
            (EXPOSED, "2020-05-03", "2020-05-03"),
        ),
        (
            0,
            0,
            None,
            "2020-05-03",
            date(2020, 5, 4),
            (LAPSED, "2020-05-03", "2020-05-03"),
        ),
        (
            1826,
            1826,
            None,
            "2020-05-03",
            date(2025, 5, 3),
            (EXPOSED, "2025-05-03", "2025-05-03"),
        ),
        (
            1826,
            1826,
            None,
            "2020-05-03",
            date(2025, 5, 4),
            (LAPSED, "2025-05-03", "2025-05-03"),
        ),
        (
            365,
            None,
            None,
            "2020-05-03",
            date(2021, 5, 3),
            (EXPOSED, "2021-05-03", None),
        ),
        (
            365,
            None,
            None,
            "2020-05-03",
            date(2099, 1, 1),
            (FORMER, "2021-05-03", None),
        ),
        (None, None, None, "2020-05-03", date(2099, 1, 1), (EXPOSED, None, None)),
        (
            0,
            10,
            None,
            "2020-05-03",
            date(2020, 5, 10),
            (FORMER, "2020-05-03", "2020-05-13"),
        ),
        (
            0,
            10,
            None,
            "2020-05-03",
            date(2020, 5, 14),
            (LAPSED, "2020-05-03", "2020-05-13"),
        ),
        (0, 0, None, "2020", date(2020, 12, 31), (EXPOSED, "2020-12-31", "2020-12-31")),
        (0, 0, None, "2020", date(2021, 1, 1), (LAPSED, "2020-12-31", "2020-12-31")),
        (0, 0, None, None, date(2099, 1, 1), (EXPOSED, None, None)),
        (0, 0, "2030", None, date(2026, 1, 1), None),
        (0, 0, "2026-01-01", None, date(2026, 1, 1), (EXPOSED, None, None)),
    ],
    ids=[
        "no period holds through the last day",
        "no period lapses the day after",
        "equal periods hold for the period",
        "equal periods lapse after it",
        "a minimum without maximum is exposed",
        "then former with no end",
        "no minimum is exposed without end",
        "a maximum alone holds after office",
        "then lapses",
        "a year holds through its last day",
        "and lapses after it",
        "a held tenure is exposed without end",
        "no window before the start",
        "a start on the day counts",
    ],
)
def test_a_window_is_exposed_then_former_then_lapsed_by_the_rules_periods(
    minimum: int | None,
    maximum: int | None,
    start: str | None,
    ended_on: str | None,
    as_of: date,
    expected: tuple[WindowState, str | None, str | None] | None,
) -> None:
    rules = [rule(minimum=minimum, maximum=maximum)]
    windows = tenure_windows(rules, tenure(start, ended_on), as_of)
    if expected is None:
        assert windows == []
        return
    state, exposed_until, former_until = expected
    assert len(windows) == 1
    assert windows[0].state == state
    assert windows[0].exposed_until == day(exposed_until)
    assert windows[0].former_until == day(former_until)


@pytest.mark.parametrize(
    ("birth", "death", "discarded"),
    [
        ("1990", None, None),
        (None, None, None),
        ("1900", None, Discard.aged),
        ("1906-12-08", None, Discard.aged),
        ("1906-12-09", None, None),
        ("1900", "2025", None),
        (None, "2021-12-08", Discard.dead),
        (None, "2021-12-09", None),
        ("2010", None, Discard.minor),
        ("2008-12-10", None, Discard.minor),
        ("2008-12-09", None, None),
        ("2008", None, Discard.minor),
        ("2008-12", None, Discard.minor),
        ("2008-11", None, None),
        ("2007", None, None),
    ],
    ids=[
        "alive and grown",
        "no dates",
        "born 120 years ago",
        "the day before the limit",
        "the day of the limit",
        "a known death stops the age rule",
        "died over five years ago",
        "died five years ago today",
        "a child",
        "the day after 18",
        "18 today",
        "a birth year that may still be under 18",
        "a birth month that may still be under 18",
        "a birth month past 18",
        "a birth year past 18",
    ],
)
def test_the_system_rules_discard_by_life_dates(
    birth: str | None, death: str | None, discarded: Discard | None
) -> None:
    assert discard_reason(birth, death, date(2026, 12, 9)) == discarded


def test_a_persons_regimes_fold_its_windows_and_drop_the_lapsed() -> None:
    may = date(2020, 5, 13)
    june = date(2020, 6, 13)
    windows = [
        window("A", EXPOSED, None, None),
        window("A", LAPSED, may, may),
        window("B", FORMER, may, june),
        window("B", FORMER, may, may),
        window("C", LAPSED, may, may),
    ]
    folded = fold_regimes(windows)
    assert [(f.regime, f.state, f.until) for f in folded] == [
        ("A", EXPOSED, None),
        ("B", FORMER, june),
    ]


@pytest.mark.parametrize(
    ("level", "topics"),
    [
        (Level.national, ["gov.executive", "gov.head", "gov.national"]),
        (Level.subregional, ["gov.executive", "gov.head", "gov.state"]),
        (Level.supranational, ["gov.executive", "gov.head", "gov.igo"]),
        (Level.submunicipal, ["gov.executive", "gov.head", "gov.muni"]),
    ],
)
def test_topics_follow_the_type_the_body_and_the_level(
    level: Level, topics: list[str]
) -> None:
    assert position_topics(["gov.head"], ["gov.executive", "gov.head"], level) == topics


def ref(namespace: str, key: str) -> RecordRef:
    return RecordRef(namespace=namespace, key=key)


@pytest.mark.asyncio
async def test_rules_for_position_follow_the_links_and_the_territory(
    conn: AsyncConnection,
    seeded: None,
    op: Operation,
) -> None:
    de = TerritoryWrite(code="de", label="Germany", level=Level.national)
    await write_territory(conn, "rigour", "de", de, op)
    us = TerritoryWrite(code="us", label="United States", level=Level.national)
    await write_territory(conn, "rigour", "us", us, op)
    de_id = (await get_territory_by_key(conn, "rigour", "de")).id
    us_id = (await get_territory_by_key(conn, "rigour", "us")).id

    async def codes(type_code: str | None, territory_id: int) -> list[str]:
        policy = await current_policy(conn)
        chain = await cached_chain(conn, territory_id)
        return [r.code for r in rules_for_position(policy, type_code, chain)]

    assert await codes(None, de_id) == []
    assert await codes("head_of_state", de_id) == ["A-1"]
    assert await codes("government.head", de_id) == ["A-1", "A-2"]
    assert await codes("government.minister", de_id) == ["A-2", "B-1"]
    assert await codes("government.minister", us_id) == []

    abroad = RuleWrite(
        regime_code="B",
        label="B-2",
        levels=[Level.national],
        scope=Scope.foreign,
        position_types=[RuleLink(type="government.minister")],
    )
    await write_rule(conn, "B-2", abroad, op)
    assert await codes("government.minister", us_id) == ["B-2"]
    assert await codes("government.minister", de_id) == ["A-2", "B-1"]


@pytest.mark.asyncio
async def test_exposure_follows_a_policy_write_once_the_kept_policy_expires(
    conn: AsyncConnection,
    seeded: None,
    op: Operation,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = 0.0
    snapshot: TTLCache[None, Policy] = TTLCache(1, ttl=5, timer=lambda: clock)
    rows: TTLCache[int, Territory] = TTLCache(10, ttl=5, timer=lambda: clock)
    monkeypatch.setattr(policy, "SNAPSHOT", snapshot)
    monkeypatch.setattr(territory_logic, "TERRITORY_ROWS", rows)
    de = TerritoryWrite(code="de", label="Germany", level=Level.national)
    await write_territory(conn, "rigour", "de", de, op)
    germany = ref("rigour", "de")
    chancellor = PositionWrite(
        label="Chancellor", territory=germany, position_type_code="government.head"
    )
    position, _ = await write_position(conn, "wikidata", "Q1", chancellor, op)

    async def answer() -> tuple[list[str], list[str]]:
        exposure = await position_exposure(conn, position)
        return exposure.rules, exposure.topics

    before = (["A-1", "A-2"], ["gov.national"])
    assert await answer() == before
    await write_rule(conn, "A-1", RuleWrite(levels=[Level.regional]), op)
    regional = TerritoryWrite(level=Level.regional, parent=ref("rigour", "eu"))
    await write_territory(conn, "rigour", "de", regional, op)
    clock = 4.0
    assert await answer() == before
    clock = 5.0
    assert await answer() == (["A-1"], ["gov.state"])


@pytest.mark.asyncio
async def test_person_exposure_reads_live_tenures_and_their_positions(
    conn: AsyncConnection,
    seeded: None,
    account: Account,
    op: Operation,
) -> None:
    de = TerritoryWrite(code="de", label="Germany", level=Level.national)
    await write_territory(conn, "rigour", "de", de, op)
    germany = ref("rigour", "de")
    await write_body_type(
        conn,
        "government",
        BodyTypeWrite(label="Government", topics=["gov.executive"]),
        op,
    )
    await write_position_type(
        conn, "government.head", PositionTypeWrite(topics=["gov.head"]), op
    )
    kept = RuleWrite(
        regime_code="A",
        label="A-3",
        levels=[Level.national],
        scope=Scope.domestic,
        after_office_minimum=0,
        after_office_maximum=10,
        position_types=[RuleLink(type="government.head")],
    )
    await write_rule(conn, "A-3", kept, op)
    await write_body(
        conn,
        "wikidata",
        "Q5",
        BodyWrite(label="Cabinet", territory=germany, body_type_code="government"),
        op,
    )
    positions = [
        (
            "Q1",
            PositionWrite(
                label="Chancellor",
                territory=germany,
                position_type_code="government.head",
            ),
        ),
        (
            "Q2",
            PositionWrite(
                label="Reich Chancellor",
                territory=germany,
                position_type_code="government.head",
                status=Status.historical,
            ),
        ),
        ("Q3", PositionWrite(label="Cabinet member", body=ref("wikidata", "Q5"))),
    ]
    for key, data in positions:
        await write_position(conn, "wikidata", key, data, op)
    person = PersonWrite(label="Olaf", facts={"birthDate": [FactWrite(value="1970")]})
    await write_person(conn, "wikidata", "Q10", person, op)
    tenures = [
        ("T1", "Q1", {"endDate": [FactWrite(value="2020-05-03")]}),
        ("T2", "Q2", {}),
        ("T3", "Q3", {}),
    ]
    for key, position, facts in tenures:
        held = TenureWrite(
            person=ref("wikidata", "Q10"),
            position=ref("wikidata", position),
            facts=facts,
        )
        await write_tenure(conn, "test", key, held, op)

    cabinet = await get_position_by_key(conn, "wikidata", "Q3")
    unaligned = await position_exposure(conn, cabinet)
    assert unaligned.rules == [] and unaligned.regimes == []
    assert unaligned.topics == ["gov.executive", "gov.national"]
    assert (await get_body_by_key(conn, "wikidata", "Q5")).id == cabinet.body_id

    olaf = await get_person_by_key(conn, "wikidata", "Q10")
    answer = await person_exposure(conn, olaf, date(2020, 5, 10))
    assert answer.discarded is None
    assert [(r.regime, r.state, r.until) for r in answer.regimes] == [
        ("A", EXPOSED, None)
    ]
    assert (answer.in_scope, answer.pending, answer.remove_on) == (True, None, None)
    by_position = {t.position.position: t for t in answer.tenures}
    chancellor = by_position[(await get_position_by_key(conn, "wikidata", "Q1")).id]
    assert chancellor.position.rules == ["A-1", "A-2", "A-3"]
    assert chancellor.position.topics == ["gov.executive", "gov.head", "gov.national"]
    assert [(w.rule, w.state) for w in chancellor.windows] == [
        ("A-1", EXPOSED),
        ("A-2", EXPOSED),
        ("A-3", FORMER),
    ]
    assert chancellor.position.in_scope
    historical = by_position[(await get_position_by_key(conn, "wikidata", "Q2")).id]
    assert historical.position.rules == [] and historical.windows == []
    assert not historical.position.in_scope
    assert by_position[cabinet.id].windows == []
    assert by_position[cabinet.id].position.in_scope

    later = await person_exposure(conn, olaf, date(2020, 6, 1))
    assert [(r.regime, r.state) for r in later.regimes] == [("A", EXPOSED)]
    narrowed = await person_exposure(conn, olaf, date(2020, 5, 10), ["B"])
    assert narrowed.regimes == [] and narrowed.in_scope

    t1 = await get_tenure_by_key(conn, "test", "T1")
    one = await tenure_exposure(conn, t1, date(2020, 5, 10))
    assert one is not None and one.windows == chancellor.windows


@pytest.mark.asyncio
async def test_batch_exposure_matches_individual_reads_in_input_order(
    conn: AsyncConnection, seeded: None, op: Operation
) -> None:
    as_of = date(2020, 5, 10)
    position = PositionWrite(label="Minister", territory=ref("rigour", "eu"))
    await write_position(conn, "test", "office", position, op)
    holder, _ = await write_person(conn, "test", "a", PersonWrite(label="A"), op)
    minor = PersonWrite(label="B", facts={"birthDate": [FactWrite(value="2010")]})
    discarded, _ = await write_person(conn, "test", "b", minor, op)
    empty, _ = await write_person(conn, "test", "c", PersonWrite(label="C"), op)
    for key in ("a", "b"):
        data = TenureWrite(person=ref("test", key), position=ref("test", "office"))
        await write_tenure(conn, "test", key, data, op)

    persons = [empty, holder, discarded]
    batch = await person_exposures(conn, persons, as_of)
    assert [p for p, _, _ in batch] == persons
    assert [len(own) for _, _, own in batch] == [0, 1, 1]
    for person, exposure, own in batch:
        assert exposure == await person_exposure(conn, person, as_of)
        assert [t.id for t in own] == [e.tenure for e in exposure.tenures]

    # A normal write refuses an unresolved position.
    await conn.execute(
        update(tenure_table)
        .where(tenure_table.c.person_key == "a")
        .values(position_key="missing")
    )
    assert await person_exposures(conn, [holder], as_of) == [
        (holder, await person_exposure(conn, holder, as_of), [])
    ]
