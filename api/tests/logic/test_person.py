from typing import Any

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite, NotFound
from cadre.logic.operation import Operation
from cadre.logic.person import (
    delete_person,
    get_person,
    get_person_by_key,
    list_persons,
    read_person,
    write_person,
)
from cadre.logic.position import write_position
from cadre.logic.retire import retire_facts
from cadre.logic.tenure.write import write_tenure
from cadre.logic.territory import get_territory_by_key, write_territory
from cadre.model import Account, Level, PersonStatus, Rank, person_table
from cadre.shapes.common import RecordRef
from cadre.shapes.fact import FactWrite
from cadre.shapes.person import PersonWrite
from cadre.shapes.position import PositionWrite
from cadre.shapes.tenure import TenureWrite
from cadre.shapes.territory import TerritoryWrite


@pytest.mark.asyncio
async def test_write_creates_then_updates_by_key(
    conn: AsyncConnection, op: Operation
) -> None:
    created, is_new = await write_person(
        conn, "wikidata", "Q61053", PersonWrite(label="Olaf Scholz"), op
    )
    assert is_new
    same_as = [RecordRef(namespace="zavod", key="de-scholz")]
    updated, is_new = await write_person(
        conn, "ep", str(created.id), PersonWrite(label="Scholz", same_as=same_as), op
    )
    assert not is_new
    assert updated.id == created.id and updated.label == "Scholz"
    read = await read_person(conn, updated)
    assert {(r.namespace, r.key) for r in read.records} == {
        ("wikidata", "Q61053"),
        ("zavod", "de-scholz"),
        ("ep", str(created.id)),
    }
    assert await get_person(conn, created.id) == updated
    assert await get_person_by_key(conn, "zavod", "de-scholz") == updated


def names(**props: list[tuple[str, str | None]]) -> dict[str, list[FactWrite]]:
    return {
        prop: [FactWrite(value=value, lang=lang) for value, lang in values]
        for prop, values in props.items()
    }


@pytest.mark.parametrize(
    ("data", "label"),
    [
        (
            PersonWrite(label="Scholz", facts=names(name=[("Olaf Scholz", "eng")])),
            "Scholz",
        ),
        (
            PersonWrite(
                facts=names(name=[("Олаф Шольц", "rus"), ("Olaf Scholz", "eng")])
            ),
            "Olaf Scholz",
        ),
        (PersonWrite(facts=names(alias=[("O. Scholz", None)])), "O. Scholz"),
        (PersonWrite(), None),
        (PersonWrite(label=None), None),
    ],
    ids=["explicit label", "picked from names", "picked from aliases", "none", "null"],
)
@pytest.mark.asyncio
async def test_label_is_picked_from_names_only_when_missing(
    conn: AsyncConnection,
    account: Account,
    data: PersonWrite,
    label: str | None,
    op: Operation,
) -> None:
    if label is None:
        with pytest.raises(InvalidWrite) as exc:
            await write_person(conn, "wikidata", "Q1", data, op)
        assert exc.value.loc == ("body", "label")
        return
    person, _ = await write_person(conn, "wikidata", "Q1", data, op)
    assert person.label == label
    kept, _ = await write_person(conn, "wikidata", "Q1", PersonWrite(), op)
    assert kept.label == label


@pytest.mark.asyncio
async def test_life_dates_are_picked_from_facts(
    conn: AsyncConnection,
    account: Account,
    op: Operation,
) -> None:
    facts = {
        "birthDate": [
            FactWrite(value="1958"),
            FactWrite(value="1958-06-14"),
            FactWrite(value="1950", rank=Rank.deprecated),
        ],
        "deathDate": [FactWrite(value="2031-05"), FactWrite(value="2030")],
    }
    dead, _ = await write_person(
        conn, "wikidata", "Q1", PersonWrite(label="A", facts=facts), op
    )
    assert (dead.birth_date, dead.death_date) == ("1958-06-14", "2030")
    alive, _ = await write_person(conn, "wikidata", "Q2", PersonWrite(label="B"), op)
    assert (alive.birth_date, alive.death_date) == (None, None)
    await conn.commit()
    death = (await read_person(conn, dead)).facts["deathDate"]
    await retire_facts(conn, op, [f.id for f in death])
    assert (await get_person(conn, dead.id)).death_date is None


@pytest.mark.asyncio
async def test_delete_frees_the_keys(conn: AsyncConnection, op: Operation) -> None:
    person, _ = await write_person(conn, "wikidata", "Q1", PersonWrite(label="A"), op)
    await write_person(conn, "wikidata", "Q2", PersonWrite(label="B"), op)
    await delete_person(conn, person.id, op)
    with pytest.raises(NotFound):
        await get_person(conn, person.id)
    assert (await list_persons(conn, 10, 0))[1] == 1
    again, is_new = await write_person(
        conn, "wikidata", "Q1", PersonWrite(label="A"), op
    )
    assert is_new and again.id != person.id


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({}, ["Q1", "Q2", "Q3"]),
        ({"query": "ANGELA"}, ["Q1"]),
        ({"query": "kasner"}, ["Q1"]),
        ({"query": "q2"}, ["Q2"]),
        ({"query": "angela q2"}, []),
        ({"query": "chancellor"}, ["Q1"]),
        ({"statuses": [PersonStatus.removed]}, ["Q3"]),
        (
            {"statuses": [PersonStatus.pending, PersonStatus.removed]},
            ["Q1", "Q2", "Q3"],
        ),
        ({"territories": ["de-by"]}, ["Q1"]),
        ({"territories": ["de"]}, ["Q1", "Q2"]),
        ({"territories": ["de", "fr"]}, ["Q1", "Q2"]),
        ({"territories": ["fr"], "query": "angela"}, []),
        ({"territories": ["it"]}, ["Q3"]),
        ({"territories": ["es"]}, []),
    ],
    ids=[
        "none",
        "label",
        "name fact",
        "record key",
        "every word",
        "held position",
        "one status",
        "statuses widen",
        "territory held",
        "territory reaches below, and its citizens",
        "territories widen",
        "filters narrow",
        "a national",
        "no one held office there or is of it",
    ],
)
@pytest.mark.asyncio
async def test_list_filters_by_search_status_and_territory(
    conn: AsyncConnection, op: Operation, filters: dict[str, Any], expected: list[str]
) -> None:
    for code, label, level, parent in [
        ("de", "Germany", Level.national, None),
        ("de-by", "Bavaria", Level.regional, "de"),
        ("fr", "France", Level.national, None),
        ("it", "Italy", Level.national, None),
        ("es", "Spain", Level.national, None),
    ]:
        data = TerritoryWrite(
            code=code,
            label=label,
            level=level,
            parent=None
            if parent is None
            else RecordRef(namespace="rigour", key=parent),
        )
        await write_territory(conn, "rigour", code, data, op)
    for key, label, territory in [
        ("Q101", "Bavarian Chancellor", "de-by"),
        ("Q102", "Mayor of Paris", "fr"),
    ]:
        territory_ref = RecordRef(namespace="rigour", key=territory)
        position = PositionWrite(label=label, territory=territory_ref)
        await write_position(conn, "wikidata", key, position, op)
    names = {"name": [FactWrite(value="Angela Dorothea Kasner")]}
    merkel = PersonWrite(label="Angela Merkel", facts=names)
    await write_person(conn, "wikidata", "Q1", merkel, op)
    citizen = {"citizenship": [FactWrite(value="de")]}
    scholz = PersonWrite(label="Olaf Scholz", facts=citizen)
    await write_person(conn, "wikidata", "Q2", scholz, op)
    national = {"nationality": [FactWrite(value="it")]}
    weidel = PersonWrite(label="Alice Weidel", facts=national)
    removed, _ = await write_person(conn, "wikidata", "Q3", weidel, op)
    await conn.execute(
        update(person_table)
        .where(person_table.c.id == removed.id)
        .values(status=PersonStatus.removed.value)
    )
    for key, holder, office in [("T1", "Q1", "Q101"), ("T2", "Q2", "Q102")]:
        held = TenureWrite(
            person=RecordRef(namespace="wikidata", key=holder),
            position=RecordRef(namespace="wikidata", key=office),
        )
        await write_tenure(conn, "test", key, held, op)
    if "territories" in filters:
        filters = {
            **filters,
            "territories": [
                (await get_territory_by_key(conn, "rigour", code)).id
                for code in filters["territories"]
            ],
        }
    results, total = await list_persons(conn, 10, 0, **filters)
    keys = [(await get_person_by_key(conn, "wikidata", k)).id for k in expected]
    assert [p.id for p in results] == keys
    assert total == len(expected)
