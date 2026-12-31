from datetime import date

import pytest
import pytest_asyncio
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import CadreError, Conflict, InvalidWrite, Merged, NotFound
from cadre.logic.body import get_body, merge_bodies, split_body, write_body
from cadre.logic.distinct import distinct_from, lift_distinction, set_distinct
from cadre.logic.fact import facts_of
from cadre.logic.operation import Operation
from cadre.logic.person import (
    delete_person,
    get_person,
    get_person_by_key,
    merge_persons,
    reconcile_persons,
    split_person,
    write_person,
)
from cadre.logic.position import (
    get_position,
    get_position_by_key,
    merge_positions,
    split_position,
    write_position,
)
from cadre.logic.removal import restrict_person
from cadre.logic.tenure.read import (
    get_tenure,
    get_tenure_by_key,
    list_tenures,
    resolve_ends,
)
from cadre.logic.tenure.write import (
    fold_duplicate_tenures,
    merge_tenures,
    split_tenure,
    write_tenure,
)
from cadre.logic.territory import (
    get_territory,
    get_territory_by_key,
    merge_territories,
    split_territory,
    write_territory,
)
from cadre.model import Level, distinction_table, person_table, tenure_table
from cadre.shapes.body import BodySplit, BodyWrite
from cadre.shapes.common import RecordRef
from cadre.shapes.fact import FactWrite
from cadre.shapes.person import PersonSplit, PersonWrite
from cadre.shapes.position import PositionSplit, PositionWrite
from cadre.shapes.reconcile import ReconcileQuery
from cadre.shapes.tenure import TenureSplit, TenureWrite
from cadre.shapes.territory import TerritorySplit, TerritoryWrite

DE = RecordRef(namespace="rigour", key="de")


def ref(namespace: str, key: str) -> RecordRef:
    return RecordRef(namespace=namespace, key=key)


def wd(*keys: str) -> list[RecordRef]:
    return [ref("wikidata", key) for key in keys]


def facts(**values: str) -> dict[str, list[FactWrite]]:
    return {prop: [FactWrite(value=value)] for prop, value in values.items()}


def term(person: str, position: str, **dates: str) -> TenureWrite:
    [holder, post] = wd(person, position)
    return TenureWrite(person=holder, position=post, facts=facts(**dates))


async def person_of(conn: AsyncConnection, tenure_key: str) -> int | None:
    tenure = await get_tenure_by_key(conn, "test", tenure_key)
    return (await resolve_ends(conn, [tenure]))[tenure.id].person_id


@pytest_asyncio.fixture
async def novaks(conn: AsyncConnection, op: Operation) -> int:
    """A father and a son merged into one person, and two positions; the person's id."""
    germany = TerritoryWrite(code="de", label="Germany", level=Level.national)
    await write_territory(conn, "rigour", "de", germany, op)
    for key, label in [("Q1", "Mayor"), ("Q2", "Mayor of the town")]:
        await write_position(
            conn, "wikidata", key, PositionWrite(label=label, territory=DE), op
        )
    for key, name, born in [("Q10", "Jan Novak", "1941"), ("Q11", "J. Novak", "1968")]:
        data = PersonWrite(facts=facts(name=name, birthDate=born))
        await write_person(conn, "wikidata", key, data, op)
    return (await merge_persons(conn, wd("Q10", "Q11"), op)).id


@pytest.mark.asyncio
async def test_records_leave_with_their_facts_for_a_new_resource_picked_from_them(
    conn: AsyncConnection, novaks: int, op: Operation
) -> None:
    assert (await get_person(conn, novaks)).birth_date == "1941"
    split = Operation(op.account, op.authz, "test")
    son = await split_person(conn, novaks, PersonSplit(records=wd("Q11")), split)
    assert son.id == 3 and son.label == "J. Novak" and son.birth_date == "1968"
    assert await get_person_by_key(conn, "wikidata", "Q11") == son
    father = await get_person(conn, novaks)
    assert father.label == "Jan Novak" and father.birth_date == "1941"
    assert [f.value for f in (await facts_of(conn, "person", novaks))["name"]] == [
        "Jan Novak"
    ]
    assert split.touched == {("person", str(novaks)), ("person", str(son.id))}
    assert [(m.resource, m.key, m.from_id, m.to_id) for m in split.moved] == [
        ("person", "Q11", novaks, son.id)
    ]


@pytest.mark.asyncio
async def test_what_the_moved_records_no_longer_say_is_gone_from_the_source(
    conn: AsyncConnection, novaks: int, op: Operation
) -> None:
    await write_person(
        conn, "wikidata", "Q11", PersonWrite(facts=facts(deathDate="2001")), op
    )
    await write_tenure(conn, "test", "T1", term("Q10", "Q1", startDate="1990"), op)
    held = await get_tenure_by_key(conn, "test", "T1")
    assert held.ended_on == "2001"
    await split_person(conn, novaks, PersonSplit(records=wd("Q11")), op)
    assert (await get_person(conn, novaks)).death_date is None
    assert (await get_tenure(conn, held.id)).ended_on is None


@pytest.mark.asyncio
async def test_a_source_gives_up_the_name_that_left_and_is_found_by_its_own(
    conn: AsyncConnection, novaks: int, op: Operation
) -> None:
    await split_person(conn, novaks, PersonSplit(records=wd("Q10")), op)
    assert (await get_person(conn, novaks)).label == "J. Novak"
    for key, name in [("Q3", "Red"), ("Q4", "Blue")]:
        body = BodyWrite(territory=DE, facts=facts(name=name))
        await write_body(conn, "wikidata", key, body, op)
        position = PositionWrite(territory=DE, facts=facts(name=name))
        await write_position(conn, "wikidata", key, position, op)
        land = TerritoryWrite(parent=DE, level=Level.regional, facts=facts(name=name))
        await write_territory(conn, "wikidata", key, land, op)
    records = wd("Q3")
    council = await merge_bodies(conn, wd("Q3", "Q4"), op)
    await split_body(conn, council.id, BodySplit(records=records, territory=DE), op)
    assert (await get_body(conn, council.id)).label == "Blue"
    seat = await merge_positions(conn, wd("Q3", "Q4"), op)
    moved = PositionSplit(records=records, territory=DE)
    await split_position(conn, seat.id, moved, op)
    assert (await get_position(conn, seat.id)).label == "Blue"
    merged = await merge_territories(conn, wd("Q3", "Q4"), op)
    part = TerritorySplit(records=records, parent=DE, level=Level.regional)
    await split_territory(conn, merged.id, part, op)
    assert (await get_territory(conn, merged.id)).label == "Blue"


@pytest.mark.asyncio
async def test_a_tombstone_redirects_to_the_holder_of_its_own_record(
    conn: AsyncConnection, novaks: int, op: Operation
) -> None:
    await split_person(conn, novaks, PersonSplit(records=wd("Q11")), op)
    with pytest.raises(Merged) as info:
        await get_person(conn, 2)
    assert info.value.survivor_id == novaks
    data = PersonSplit(records=[ref("ep", "2")], label="J. Novak")
    created = await split_person(conn, novaks, data, op)
    with pytest.raises(Merged) as info:
        await get_person(conn, 2)
    assert info.value.survivor_id == created.id


@pytest.mark.parametrize(
    ("source", "records", "error", "loc"),
    [
        (1, [("ep", "1")], InvalidWrite, ("body", "records", 0)),
        (
            1,
            [("wikidata", "Q11"), ("wikidata", "Q9")],
            NotFound,
            ("body", "records", 1),
        ),
        (1, [("wikidata", "Q12")], Conflict, ("body", "records", 0)),
        (2, [("wikidata", "Q11")], Merged, None),
        (9, [("wikidata", "Q11")], NotFound, None),
        # Without a label, or a name on the moved records, there is nothing to call it.
        (1, [("ep", "2")], InvalidWrite, ("body", "label")),
    ],
)
@pytest.mark.asyncio
async def test_split_refuses_what_is_not_the_sources_to_give(
    conn: AsyncConnection,
    novaks: int,
    op: Operation,
    source: int,
    records: list[tuple[str, str]],
    error: type[CadreError],
    loc: tuple[str | int, ...] | None,
) -> None:
    await write_person(conn, "wikidata", "Q12", PersonWrite(label="Other"), op)
    data = PersonSplit(records=[ref(*record) for record in records])
    with pytest.raises(error) as info:
        await split_person(conn, source, data, op)
    assert info.value.loc == loc


@pytest.mark.asyncio
async def test_a_person_a_human_decided_about_is_not_split(
    conn: AsyncConnection, novaks: int, op: Operation
) -> None:
    await restrict_person(conn, novaks, op)
    with pytest.raises(Conflict):
        await split_person(conn, novaks, PersonSplit(records=wd("Q11")), op)


@pytest.mark.asyncio
async def test_a_split_does_not_restart_the_removal_clock(
    conn: AsyncConnection, novaks: int, op: Operation
) -> None:
    left = date(2020, 1, 1)
    await conn.execute(update(person_table).values(out_of_scope_since=left))
    son = await split_person(conn, novaks, PersonSplit(records=wd("Q11")), op)
    assert son.out_of_scope_since == left


@pytest.mark.parametrize("rerun", [False, True], ids=["as-folded", "after-a-rerun"])
@pytest.mark.asyncio
async def test_a_person_split_takes_apart_the_tenures_it_runs_through(
    conn: AsyncConnection, novaks: int, op: Operation, rerun: bool
) -> None:
    """Whichever source wrote the folded tenure last, each side gets its own back."""
    alone = term("Q11", "Q2", startDate="2010-01")
    await write_tenure(conn, "test", "alone", alone, op)
    his = term("Q10", "Q1", startDate="1990-05", endDate="1994-05")
    sons = term("Q11", "Q1", startDate="1990-05-02")
    first, _ = await write_tenure(conn, "test", "father", his, op)
    folded, created = await write_tenure(conn, "test", "son", sons, op)
    assert not created and folded.id == first.id
    if rerun:
        await write_tenure(conn, "test", "son", sons, op)
    else:
        await write_tenure(conn, "test", "father", his, op)

    split = Operation(op.account, op.authz, "test")
    son = await split_person(conn, novaks, PersonSplit(records=wd("Q11")), split)
    assert await person_of(conn, "father") == novaks
    assert await person_of(conn, "son") == son.id
    assert await person_of(conn, "alone") == son.id
    father_tenure = await get_tenure_by_key(conn, "test", "father")
    son_tenure = await get_tenure_by_key(conn, "test", "son")
    assert father_tenure.id == first.id
    assert (father_tenure.start_date, father_tenure.end_date) == ("1990-05", "1994-05")
    assert (son_tenure.start_date, son_tenure.end_date) == ("1990-05-02", None)
    assert ("tenure", str(son_tenure.id)) in split.touched
    with pytest.raises(Merged) as info:
        await get_tenure(conn, first.id + 1)
    assert info.value.survivor_id == son_tenure.id


@pytest.mark.asyncio
async def test_the_sweeps_folds_are_taken_apart_as_a_writes_are(
    conn: AsyncConnection, novaks: int, op: Operation
) -> None:
    await write_person(conn, "wikidata", "Q12", PersonWrite(label="Jan N."), op)
    await write_tenure(conn, "test", "a", term("Q10", "Q1", startDate="1990-05"), op)
    await write_tenure(conn, "test", "b", term("Q12", "Q1", startDate="1990-05"), op)
    await merge_persons(conn, wd("Q10", "Q12"), op)
    assert await fold_duplicate_tenures(conn) == 1
    data = PersonSplit(records=wd("Q12"), label="Jan N.")
    other = await split_person(conn, novaks, data, op)
    assert await person_of(conn, "a") == novaks
    assert await person_of(conn, "b") == other.id


@pytest.mark.asyncio
async def test_a_position_split_takes_apart_the_tenures_it_runs_through(
    conn: AsyncConnection, novaks: int, op: Operation
) -> None:
    kept = await merge_positions(conn, wd("Q1", "Q2"), op)
    await write_tenure(conn, "test", "a", term("Q10", "Q1", startDate="1990-05"), op)
    await write_tenure(conn, "test", "b", term("Q10", "Q2", startDate="1990-05"), op)
    data = PositionSplit(records=wd("Q2"), label="Mayor of the town", territory=DE)
    created = await split_position(conn, kept.id, data, op)
    assert await get_position_by_key(conn, "wikidata", "Q2") == created
    for key, position in [("a", kept.id), ("b", created.id)]:
        tenure = await get_tenure_by_key(conn, "test", key)
        assert (await resolve_ends(conn, [tenure]))[tenure.id].position_id == position
    for position in (kept.id, created.id):
        country = (await facts_of(conn, "position", position))["country"]
        assert [f.value for f in country] == ["de"]
    with pytest.raises(InvalidWrite) as info:
        bare = PositionSplit(records=[ref("ep", "2")], label="Mayor")
        await split_position(conn, kept.id, bare, op)
    assert info.value.loc == ("body", "territory")


@pytest.mark.asyncio
async def test_a_tenure_split_takes_the_ends_given_or_those_its_records_name(
    conn: AsyncConnection, novaks: int, op: Operation
) -> None:
    for key in ("a", "b", "c"):
        data = term("Q10", "Q1", startDate="1990-05")
        tenure, _ = await write_tenure(conn, "test", key, data, op)
    same = await split_tenure(
        conn, tenure.id, TenureSplit(records=[ref("test", "b")]), op
    )
    [mayor] = wd("Q2")
    data_c = TenureSplit(records=[ref("test", "c")], position=mayor)
    moved = await split_tenure(conn, tenure.id, data_c, op)
    ends = await resolve_ends(conn, [tenure, same, moved])
    assert ends[same.id] == ends[tenure.id]
    assert ends[moved.id].person_id == novaks
    assert ends[moved.id].position_id == 2
    assert same.start_date == moved.start_date == "1990-05"
    assert await fold_duplicate_tenures(conn) == 0


@pytest.mark.asyncio
async def test_a_split_pair_stays_apart_until_its_mark_is_lifted(
    conn: AsyncConnection, novaks: int, op: Operation
) -> None:
    son = await split_person(conn, novaks, PersonSplit(records=wd("Q11")), op)
    again = PersonWrite(same_as=wd("Q10"))

    async def refused() -> None:
        with pytest.raises(Conflict, match="distinct"):
            await merge_persons(conn, wd("Q10", "Q11"), op)
        with pytest.raises(Conflict, match="distinct"):
            await write_person(conn, "wikidata", "Q11", again, op)

    await refused()
    await write_person(conn, "wikidata", "Q12", PersonWrite(label="Jan N. jr."), op)
    third = await merge_persons(conn, wd("Q11", "Q12"), op)
    assert third.id == son.id
    await write_person(conn, "wikidata", "Q13", PersonWrite(label="Novak"), op)
    await refused()
    assert await distinct_from(conn, "person", novaks) == [third.id]
    assert await distinct_from(conn, "person", third.id) == [novaks]
    with pytest.raises(NotFound):
        await lift_distinction(conn, person_table, novaks, 9, op)
    await lift_distinction(conn, person_table, third.id, novaks, op)
    assert (await write_person(conn, "wikidata", "Q11", again, op)).row.id == novaks


@pytest.mark.asyncio
async def test_a_mark_follows_a_side_that_is_merged_away(
    conn: AsyncConnection, op: Operation
) -> None:
    for key in ("Q1", "Q2"):
        await write_person(conn, "wikidata", key, PersonWrite(label=key), op)
    await write_person(
        conn, "wikidata", "Q3", PersonWrite(label="Q3", same_as=wd("Q4")), op
    )
    split = PersonSplit(records=wd("Q4"), label="Q4")
    fourth = await split_person(conn, 3, split, op)
    await merge_persons(conn, wd("Q1", "Q4"), op)
    assert fourth.id == 4
    with pytest.raises(Conflict, match="distinct"):
        await merge_persons(conn, wd("Q1", "Q3"), op)
    assert (await merge_persons(conn, wd("Q2", "Q3"), op)).id == 2
    with pytest.raises(Conflict, match="distinct"):
        await merge_persons(conn, wd("Q1", "Q2"), op)


@pytest.mark.parametrize("leaving", [("wikidata", "Q2"), ("ep", "2")])
@pytest.mark.asyncio
async def test_both_sides_of_a_split_keep_the_marks_the_resource_had(
    conn: AsyncConnection, op: Operation, leaving: tuple[str, str]
) -> None:
    for key in ("Q1", "Q2", "Q3"):
        await write_person(conn, "wikidata", key, PersonWrite(label=key), op)
    await set_distinct(conn, person_table, 2, 3, op)
    await merge_persons(conn, wd("Q1", "Q2"), op)
    split = PersonSplit(records=[ref(*leaving)], label="Q2")
    created = await split_person(conn, 1, split, op)
    assert await distinct_from(conn, "person", created.id) == [1, 3]
    assert await distinct_from(conn, "person", 1) == [3, created.id]
    for key in ("Q1", "Q2"):
        with pytest.raises(Conflict, match="distinct"):
            await merge_persons(conn, wd(key, "Q3"), op)


@pytest.mark.asyncio
async def test_into_moves_a_forgotten_record_to_the_other_side(
    conn: AsyncConnection, novaks: int, op: Operation
) -> None:
    named = TenureWrite(person=ref("ep", "2"), position=wd("Q1")[0])
    await write_tenure(conn, "test", "T1", named, op)
    await write_person(conn, "ep", "2", PersonWrite(facts=facts(deathDate="2001")), op)
    son = await split_person(conn, novaks, PersonSplit(records=wd("Q11")), op)
    assert await person_of(conn, "T1") == novaks
    data = PersonSplit(records=[ref("ep", "2")], into=son.id)
    held = await split_person(conn, novaks, data, op)
    assert held.id == son.id and held.label == "J. Novak"
    assert held.death_date == "2001"
    assert (await get_person(conn, novaks)).death_date is None
    assert await person_of(conn, "T1") == son.id
    with pytest.raises(Merged) as info:
        await get_person(conn, 2)
    assert info.value.survivor_id == son.id


@pytest.mark.asyncio
async def test_a_tenure_split_into_another_leaves_that_ones_ends_alone(
    conn: AsyncConnection, novaks: int, op: Operation
) -> None:
    for key, data in [
        ("T1", term("Q10", "Q1", startDate="1990")),
        ("T2", term("Q10", "Q1", endDate="1995")),
        ("T3", term("Q11", "Q1", startDate="1993")),
    ]:
        await write_tenure(conn, "test", key, data, op)
    first = await merge_tenures(conn, [ref("test", "T1"), ref("test", "T2")], op)
    third = await get_tenure_by_key(conn, "test", "T3")
    await set_distinct(conn, tenure_table, first.id, third.id, op)
    split = TenureSplit(records=[ref("test", "T2")], into=third.id)
    held = await split_tenure(conn, first.id, split, op)
    assert held.id == third.id and held.person_key == "Q11"
    assert (held.start_date, held.end_date) == ("1993", "1995")
    left = await get_tenure(conn, first.id)
    assert (left.start_date, left.end_date) == ("1990", None)


@pytest.mark.parametrize(
    ("into", "key", "error", "match"),
    [
        (1, ("wikidata", "Q11"), InvalidWrite, "into itself"),
        (99, ("wikidata", "Q11"), NotFound, "No person with id 99"),
        (2, ("wikidata", "Q11"), Merged, "merged"),
        (3, ("wikidata", "Q11"), Conflict, "not marked distinct"),
        (4, ("ep", "2"), Conflict, "2 and 4 are marked distinct"),
        (5, ("wikidata", "Q11"), Conflict, "restricted"),
    ],
    ids=["itself", "unknown", "tombstone", "unmarked", "told apart", "restricted"],
)
@pytest.mark.asyncio
async def test_into_refuses_a_resource_that_cannot_take_the_records(
    conn: AsyncConnection,
    op: Operation,
    into: int,
    key: tuple[str, str],
    error: type[CadreError],
    match: str,
) -> None:
    for wikidata in ("Q10", "Q11", "Q12", "Q13", "Q14"):
        await write_person(conn, "wikidata", wikidata, PersonWrite(label="X"), op)
    await set_distinct(conn, person_table, 2, 4, op)
    await set_distinct(conn, person_table, 1, 5, op)
    await merge_persons(conn, wd("Q10", "Q11"), op)
    await restrict_person(conn, 5, op)
    with pytest.raises(error, match=match):
        await split_person(conn, 1, PersonSplit(records=[ref(*key)], into=into), op)


@pytest.mark.asyncio
async def test_a_deleted_resource_leaves_no_mark(
    conn: AsyncConnection, novaks: int, op: Operation
) -> None:
    son = await split_person(conn, novaks, PersonSplit(records=wd("Q11")), op)
    await delete_person(conn, son.id, op)
    assert (await conn.execute(select(distinction_table))).all() == []


@pytest.mark.asyncio
async def test_a_split_pair_is_no_double_but_both_are_found_by_name(
    conn: AsyncConnection, novaks: int, op: Operation
) -> None:
    son = await split_person(conn, novaks, PersonSplit(records=wd("Q11")), op)
    await write_person(conn, "wikidata", "Q12", PersonWrite(label="Novak"), op)

    async def found(**query: object) -> tuple[set[int], int]:
        asked = ReconcileQuery.model_validate(query)
        hits, total = await reconcile_persons(conn, asked)
        return {hit.id for hit in hits}, total

    assert await found(names=["Novak"]) == ({novaks, son.id, 4}, 3)
    assert await found(like=wd("Q10")[0]) == ({4}, 1)
    assert await found(like=wd("Q11")[0]) == ({4}, 1)
    await merge_persons(conn, wd("Q11", "Q12"), op)
    assert await found(like=wd("Q10")[0]) == (set(), 0)


@pytest.mark.asyncio
async def test_what_names_a_body_or_territory_by_id_stays(
    conn: AsyncConnection, novaks: int, op: Operation
) -> None:
    for key in ("Q20", "Q21"):
        await write_body(conn, "wikidata", key, BodyWrite(label=key, territory=DE), op)
        land = TerritoryWrite(label=key, level=Level.regional, parent=DE)
        await write_territory(conn, "wikidata", key, land, op)
    [body, land_ref] = wd("Q21", "Q21")
    seat = PositionWrite(label="Member", territory=land_ref, body=body)
    await write_position(conn, "wikidata", "Q3", seat, op)
    kept = await merge_bodies(conn, wd("Q20", "Q21"), op)
    data = BodySplit(records=wd("Q21"), label="Council", territory=DE)
    council = await split_body(conn, kept.id, data, op)
    assert council.label == "Council"
    assert (await get_body(conn, kept.id)).label == "Q20"
    region = await merge_territories(conn, wd("Q20", "Q21"), op)
    split = TerritorySplit(
        records=wd("Q21"), label="Land", level=Level.regional, parent=DE
    )
    created = await split_territory(conn, region.id, split, op)
    assert await get_territory(conn, created.id) == created
    member = await get_position_by_key(conn, "wikidata", "Q3")
    assert (member.body_id, member.territory_id) == (kept.id, region.id)
    assert (await get_position(conn, member.id)) == member


@pytest.mark.parametrize(
    ("records", "fields", "error"),
    [
        ([("rigour", "de")], {"parent": DE, "level": "national"}, Conflict),
        # A chain must end in a territory of rigour's.
        ([("wikidata", "Q183")], {"level": "national"}, InvalidWrite),
        ([("wikidata", "Q183")], {"level": "national", "code": "de"}, InvalidWrite),
    ],
    ids=["rigours-record", "no-parent", "taken-code"],
)
@pytest.mark.asyncio
async def test_a_territory_split_keeps_the_hierarchy_and_rigours_own(
    conn: AsyncConnection,
    novaks: int,
    op: Operation,
    records: list[tuple[str, str]],
    fields: dict[str, object],
    error: type[CadreError],
) -> None:
    data = TerritoryWrite(same_as=wd("Q183"))
    await write_territory(conn, "rigour", "de", data, op)
    germany = await get_territory_by_key(conn, "rigour", "de")
    split = TerritorySplit.model_validate(
        {"records": [ref(*r) for r in records], "label": "Germany", **fields}
    )
    with pytest.raises(error):
        await split_territory(conn, germany.id, split, op)


@pytest.mark.asyncio
async def test_an_explicit_tenure_merge_is_refused_for_a_split_pair(
    conn: AsyncConnection, novaks: int, op: Operation
) -> None:
    for key in ("a", "b"):
        data = term("Q10", "Q1", startDate="1990-05")
        tenure, _ = await write_tenure(conn, "test", key, data, op)
    await split_tenure(conn, tenure.id, TenureSplit(records=[ref("test", "b")]), op)
    with pytest.raises(Conflict, match="distinct"):
        await merge_tenures(conn, [ref("test", "a"), ref("test", "b")], op)
    rows, _ = await list_tenures(conn, 10, 0)
    assert len(rows) == 2
