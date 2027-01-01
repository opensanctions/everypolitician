from datetime import UTC, datetime
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import CadreError, InvalidWrite, NotFound
from cadre.logic.body import get_body_by_key, write_body
from cadre.logic.fact import facts_of
from cadre.logic.operation import Operation
from cadre.logic.position import (
    delete_position,
    delete_successor,
    get_position,
    get_position_by_key,
    list_positions,
    list_predecessors,
    list_successors,
    read_position,
    refresh_position_facts,
    refresh_position_statuses,
    write_position,
    write_successor,
)
from cadre.logic.record import update_resource
from cadre.logic.retire import retire_facts
from cadre.logic.territory import get_territory_by_key, write_territory
from cadre.logic.types import write_body_type, write_position_type
from cadre.model import Account, Level, Rank, Role, Status, territory_table
from cadre.shapes.body import BodyWrite
from cadre.shapes.common import RecordRef
from cadre.shapes.fact import FactWrite
from cadre.shapes.position import PositionWrite, SuccessorWrite
from cadre.shapes.territory import TerritoryWrite
from cadre.shapes.types import BodyTypeWrite, PositionTypeWrite


def ref(namespace: str, key: str) -> RecordRef:
    return RecordRef(namespace=namespace, key=key)


def position(label: str, territory: str = "de", **kwargs: object) -> PositionWrite:
    data: dict[str, object] = {"label": label, "territory": ref("rigour", territory)}
    data.update(kwargs)
    return PositionWrite.model_validate(data)


@pytest_asyncio.fixture
async def places(conn: AsyncConnection, op: Operation) -> None:
    for code in ("de", "fr"):
        data = TerritoryWrite(code=code, label=code, level=Level.national)
        await write_territory(conn, "rigour", code, data, op)
    bavaria = TerritoryWrite(
        code="de-by", label="Bavaria", level=Level.regional, parent=ref("rigour", "de")
    )
    await write_territory(conn, "rigour", "de-by", bavaria, op)
    munich = TerritoryWrite(
        label="Munich", level=Level.municipal, parent=ref("rigour", "de-by")
    )
    await write_territory(conn, "geonames", "2867714", munich, op)
    await write_body_type(conn, "government", BodyTypeWrite(label="Government"), op)
    for code in ("government.minister", "government.head"):
        position_type = PositionTypeWrite(role=Role.member, label=code)
        await write_position_type(conn, code, position_type, op)
    government = BodyWrite(label="Bundesregierung", territory=ref("rigour", "de"))
    await write_body(conn, "wikidata", "Q154353", government, op)


@pytest_asyncio.fixture
async def positions(
    conn: AsyncConnection,
    places: None,
    op: Operation,
) -> None:
    for key, data in [
        (
            "Q1",
            position(
                "Chancellor",
                position_type_code="government.head",
                body=ref("wikidata", "Q154353"),
            ),
        ),
        (
            "Q2",
            position(
                "Minister of Finance",
                position_type_code="government.minister",
                body=ref("wikidata", "Q154353"),
            ),
        ),
        (
            "Q3",
            position(
                "Mayor of Munich",
                facts={"name": [FactWrite(value="Oberbürgermeister", lang="deu")]},
            ),
        ),
        (
            "Q4",
            position(
                "Prime Minister",
                "fr",
                position_type_code="government.head",
                status=Status.dissolved,
            ),
        ),
    ]:
        await write_position(conn, "wikidata", key, data, op)


@pytest.mark.asyncio
async def test_write_creates_then_updates_by_key(
    conn: AsyncConnection,
    places: None,
    account: Account,
    op: Operation,
) -> None:
    de = await get_territory_by_key(conn, "rigour", "de")
    government = await get_body_by_key(conn, "wikidata", "Q154353")
    created, is_new = await write_position(
        conn,
        "wikidata",
        "Q1",
        position("Chancellor", body=ref("wikidata", "Q154353"), expected_size=1),
        op,
    )
    assert is_new
    assert created.territory_id == de.id and created.body_id == government.id
    assert created.position_type_code is None
    assert created.status == Status.active
    read = await read_position(conn, created)
    assert {(r.namespace, r.key) for r in read.records} == {
        ("wikidata", "Q1"),
        ("ep", str(created.id)),
    }
    assert await get_position(conn, created.id) == created
    assert await get_position_by_key(conn, "ep", str(created.id)) == created


@pytest.mark.asyncio
async def test_alignment_survives_a_partial_write(
    conn: AsyncConnection,
    places: None,
    account: Account,
    op: Operation,
) -> None:
    await write_position(conn, "wikidata", "Q1", position("Chancellor"), op)
    aligned, _ = await write_position(
        conn, "wikidata", "Q1", PositionWrite(position_type_code="government.head"), op
    )
    assert aligned.label == "Chancellor"
    relabeled, _ = await write_position(
        conn, "wikidata", "Q1", position("Federal Chancellor"), op
    )
    assert relabeled.position_type_code == "government.head"
    assert relabeled.label == "Federal Chancellor"


@pytest.mark.parametrize(
    ("data", "loc"),
    [
        (position("X", "xx"), ("body", "territory")),
        (
            position("X", receiving_territory=ref("rigour", "xx")),
            ("body", "receiving_territory"),
        ),
        (position("X", body=ref("wikidata", "Q999")), ("body", "body")),
        (position("X", position_type_code="nothing"), ("body", "position_type_code")),
    ],
    ids=["territory", "receiving territory", "body", "position type"],
)
@pytest.mark.asyncio
async def test_unknown_references_are_not_found(
    conn: AsyncConnection,
    places: None,
    data: PositionWrite,
    loc: tuple[str, ...],
    account: Account,
    op: Operation,
) -> None:
    with pytest.raises(NotFound) as exc:
        await write_position(conn, "wikidata", "Q1", data, op)
    assert exc.value.loc == loc


@pytest.mark.asyncio
async def test_delete_removes_the_position(
    conn: AsyncConnection,
    positions: None,
    op: Operation,
) -> None:
    chancellor = await get_position_by_key(conn, "wikidata", "Q1")
    await delete_position(conn, chancellor.id, op)
    with pytest.raises(NotFound):
        await get_position_by_key(conn, "wikidata", "Q1")
    assert (await list_positions(conn, 10, 0))[1] == 3


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({}, ["Q1", "Q2", "Q3", "Q4"]),
        ({"territories": ["de"]}, ["Q1", "Q2", "Q3"]),
        ({"territories": ["de"], "position_types": ["government.head"]}, ["Q1"]),
        (
            {"position_types": ["government.head", "government.minister"]},
            ["Q1", "Q2", "Q4"],
        ),
        ({"bodies": ["Q154353"]}, ["Q1", "Q2"]),
        ({"aligned": True}, ["Q1", "Q2", "Q4"]),
        ({"aligned": False}, ["Q3"]),
        ({"territories": ["fr"], "aligned": False}, []),
        ({"statuses": [Status.dissolved]}, ["Q4"]),
        ({"statuses": [Status.active, Status.dissolved]}, ["Q1", "Q2", "Q3", "Q4"]),
        ({"query": "minis"}, ["Q2", "Q4"]),
        ({"query": "MINISTER finance"}, ["Q2"]),
        ({"query": "Oberbürgermeister"}, ["Q3"]),
        ({"query": "q4"}, ["Q4"]),
        ({"query": "bundesregierung"}, ["Q1", "Q2"]),
        ({"query": "minister", "territories": ["de"]}, ["Q2"]),
        ({"query": " – "}, ["Q1", "Q2", "Q3", "Q4"]),
        ({"query": "nothing"}, []),
    ],
    ids=[
        "none",
        "territory",
        "territory and type",
        "either type",
        "body",
        "aligned",
        "not aligned",
        "nothing in both",
        "status",
        "either status",
        "label prefix",
        "every word, any case",
        "name fact",
        "record key",
        "neighbour label",
        "search and territory",
        "no words",
        "no match",
    ],
)
@pytest.mark.asyncio
async def test_list_filters_by_territory_body_type_alignment_status_and_search(
    conn: AsyncConnection,
    positions: None,
    filters: dict[str, Any],
    expected: list[str],
) -> None:
    if "territories" in filters:
        filters["territories"] = [
            (await get_territory_by_key(conn, "rigour", t)).id
            for t in filters["territories"]
        ]
    if "bodies" in filters:
        filters["bodies"] = [
            (await get_body_by_key(conn, "wikidata", b)).id for b in filters["bodies"]
        ]
    results, total = await list_positions(conn, 10, 0, **filters)
    ids = [(await get_position_by_key(conn, "wikidata", k)).id for k in expected]
    assert [p.id for p in results] == ids
    assert total == len(expected)


async def position_id(conn: AsyncConnection, key: str) -> int:
    return (await get_position_by_key(conn, "wikidata", key)).id


def successor(key: str, **kwargs: object) -> SuccessorWrite:
    data: dict[str, object] = {"successor": ref("wikidata", key)}
    data.update(kwargs)
    return SuccessorWrite.model_validate(data)


@pytest.mark.asyncio
async def test_successor_write_upserts_on_the_pair(
    conn: AsyncConnection,
    positions: None,
    op: Operation,
) -> None:
    created, is_new = await write_successor(
        conn, "wikidata", "Q1", successor("Q2", note="split"), op
    )
    assert is_new
    assert created.predecessor_id == await position_id(conn, "Q1")
    assert created.successor_id == await position_id(conn, "Q2")
    sourced, is_new = await write_successor(
        conn, "wikidata", "Q1", successor("Q2", source_url="https://example.org"), op
    )
    assert not is_new
    assert sourced.note == "split" and sourced.source_url == "https://example.org"
    assert sourced.created_at == created.created_at
    reset, _ = await write_successor(
        conn, "wikidata", "Q1", successor("Q2", note=None), op
    )
    assert reset.note is None and reset.source_url == "https://example.org"


@pytest.mark.asyncio
async def test_link_changes_mark_both_positions_changed(
    conn: AsyncConnection,
    positions: None,
    op: Operation,
) -> None:
    async def changed() -> list[datetime]:
        return [
            (await get_position_by_key(conn, "wikidata", k)).changed_at
            for k in ("Q1", "Q2", "Q3")
        ]

    await conn.commit()
    before = await changed()
    await write_successor(conn, "wikidata", "Q1", successor("Q2", note="split"), op)
    await conn.commit()
    linked = await changed()
    assert linked[0] > before[0] and linked[1] > before[1] and linked[2] == before[2]
    await write_successor(conn, "wikidata", "Q1", successor("Q2", note="split"), op)
    await conn.commit()
    assert await changed() == linked
    q1, q2 = await position_id(conn, "Q1"), await position_id(conn, "Q2")
    await delete_successor(conn, q1, q2, op)
    await conn.commit()
    unlinked = await changed()
    assert unlinked[0] > linked[0] and unlinked[1] > linked[1]


@pytest.mark.parametrize(
    ("key", "error"),
    [("Q999", NotFound), ("Q1", InvalidWrite)],
    ids=["unknown", "itself"],
)
@pytest.mark.asyncio
async def test_successor_is_another_known_position(
    conn: AsyncConnection,
    positions: None,
    key: str,
    error: type[CadreError],
    op: Operation,
) -> None:
    with pytest.raises(error) as exc:
        await write_successor(conn, "wikidata", "Q1", successor(key), op)
    assert exc.value.loc == ("body", "successor")


@pytest.mark.asyncio
async def test_links_list_from_either_end(
    conn: AsyncConnection,
    positions: None,
    op: Operation,
) -> None:
    for predecessor, key in [("Q1", "Q3"), ("Q1", "Q2"), ("Q4", "Q2")]:
        await write_successor(conn, "wikidata", predecessor, successor(key), op)
    q1, q2 = await position_id(conn, "Q1"), await position_id(conn, "Q2")
    successors = await list_successors(conn, q1)
    assert [s.successor_id for s in successors] == [q2, await position_id(conn, "Q3")]
    predecessors = await list_predecessors(conn, q2)
    assert [p.predecessor_id for p in predecessors] == [
        q1,
        await position_id(conn, "Q4"),
    ]
    assert await list_successors(conn, q2) == []
    with pytest.raises(NotFound):
        await list_predecessors(conn, 999)


@pytest.mark.asyncio
async def test_delete_successor_removes_the_one_link(
    conn: AsyncConnection,
    positions: None,
    op: Operation,
) -> None:
    for key in ("Q2", "Q3"):
        await write_successor(conn, "wikidata", "Q1", successor(key), op)
    q1, q2 = await position_id(conn, "Q1"), await position_id(conn, "Q2")
    await delete_successor(conn, q1, q2, op)
    remaining = await list_successors(conn, q1)
    assert [s.successor_id for s in remaining] == [await position_id(conn, "Q3")]
    with pytest.raises(NotFound):
        await delete_successor(conn, q1, q2, op)


@pytest.mark.asyncio
async def test_delete_waits_for_successor_links(
    conn: AsyncConnection,
    positions: None,
    op: Operation,
) -> None:
    await write_successor(conn, "wikidata", "Q1", successor("Q2"), op)
    q1, q2 = await position_id(conn, "Q1"), await position_id(conn, "Q2")
    for end in (q1, q2):
        with pytest.raises(InvalidWrite):
            await delete_position(conn, end, op)
    await delete_successor(conn, q1, q2, op)
    await delete_position(conn, q1, op)
    await delete_position(conn, q2, op)


@pytest.mark.parametrize(
    ("label", "names", "picked"),
    [
        ("Chancellor", [("Bundeskanzler", "deu")], "Chancellor"),
        (None, [("Bundeskanzler", "deu"), ("Chancellor", "eng")], "Chancellor"),
        (None, [], None),
    ],
    ids=["explicit label", "picked from names", "none"],
)
@pytest.mark.asyncio
async def test_label_is_picked_from_names_only_when_missing(
    conn: AsyncConnection,
    places: None,
    account: Account,
    label: str | None,
    names: list[tuple[str, str]],
    picked: str | None,
    op: Operation,
) -> None:
    facts = {"name": [FactWrite(value=v, lang=lang) for v, lang in names]}
    data = PositionWrite(label=label, territory=ref("rigour", "de"), facts=facts)
    if picked is None:
        with pytest.raises(InvalidWrite) as exc:
            await write_position(conn, "wikidata", "Q9", data, op)
        assert exc.value.loc == ("body", "label")
        return
    written, _ = await write_position(conn, "wikidata", "Q9", data, op)
    assert written.label == picked
    kept, _ = await write_position(conn, "wikidata", "Q9", PositionWrite(), op)
    assert kept.label == picked


@pytest.mark.parametrize(
    ("territory", "written", "dissolved", "status", "swept"),
    [
        (("rigour", "de"), Status.active, None, Status.active, Status.active),
        (("rigour", "de"), Status.dissolved, None, Status.dissolved, Status.dissolved),
        (("rigour", "suhh"), Status.active, None, Status.historical, Status.historical),
        (
            ("rigour", "su-ru"),
            Status.active,
            None,
            Status.historical,
            Status.historical,
        ),
        (("rigour", "de"), Status.active, "2020", Status.dissolved, Status.dissolved),
        (("rigour", "de"), Status.active, "2099", Status.active, Status.dissolved),
        (
            ("rigour", "suhh"),
            Status.active,
            "2020",
            Status.historical,
            Status.historical,
        ),
    ],
    ids=[
        "as written",
        "dissolved stays",
        "historical territory",
        "historical above",
        "dissolution date passed",
        "dissolution date to come waits for reprocess",
        "historical outranks dissolved",
    ],
)
@pytest.mark.asyncio
async def test_status_follows_the_territory_then_the_dissolution_date(
    conn: AsyncConnection,
    places: None,
    account: Account,
    territory: tuple[str, str],
    written: Status,
    dissolved: str | None,
    status: Status,
    swept: Status,
    op: Operation,
) -> None:
    soviet = TerritoryWrite(
        code="suhh", label="USSR", level=Level.national, status=Status.historical
    )
    await write_territory(conn, "rigour", "suhh", soviet, op)
    rsfsr = TerritoryWrite(
        code="su-ru", label="RSFSR", level=Level.regional, parent=ref("rigour", "suhh")
    )
    await write_territory(conn, "rigour", "su-ru", rsfsr, op)
    waiting = PositionWrite(
        label="Deputy",
        territory=ref("rigour", "de"),
        facts={"dissolutionDate": [FactWrite(value="2099")]},
    )
    neighbour, _ = await write_position(conn, "wikidata", "Q8", waiting, op)
    facts = {"dissolutionDate": [FactWrite(value=dissolved)]} if dissolved else {}
    data = PositionWrite(
        label="Chairman", territory=ref(*territory), status=written, facts=facts
    )
    created, _ = await write_position(conn, "wikidata", "Q9", data, op)
    assert created.status == status and created.dissolution_date == dissolved
    kept, _ = await write_position(conn, "wikidata", "Q9", PositionWrite(), op)
    assert kept.status == status
    await conn.commit()
    await refresh_position_statuses(conn, datetime(2100, 1, 1, tzinfo=UTC))
    assert (await get_position(conn, created.id)).status == swept
    assert (await get_position(conn, neighbour.id)).status == Status.dissolved


@pytest.mark.parametrize(
    ("territory", "body", "expected"),
    [("fr", "Q154353", "fr"), (None, "Q154353", "de"), (None, None, None)],
    ids=["given wins", "taken from the body", "neither"],
)
@pytest.mark.asyncio
async def test_territory_is_taken_from_the_body_when_missing(
    conn: AsyncConnection,
    places: None,
    account: Account,
    territory: str | None,
    body: str | None,
    expected: str | None,
    op: Operation,
) -> None:
    data = PositionWrite(
        label="Minister",
        territory=None if territory is None else ref("rigour", territory),
        body=None if body is None else ref("wikidata", body),
    )
    if expected is None:
        with pytest.raises(InvalidWrite) as exc:
            await write_position(conn, "wikidata", "Q9", data, op)
        assert exc.value.loc == ("body", "territory")
        return
    written, _ = await write_position(conn, "wikidata", "Q9", data, op)
    assert (
        written.territory_id
        == (await get_territory_by_key(conn, "rigour", expected)).id
    )
    nulled = PositionWrite(territory=None)
    taken, _ = await write_position(conn, "wikidata", "Q9", nulled, op)
    assert taken.territory_id == (await get_territory_by_key(conn, "rigour", "de")).id


@pytest.mark.asyncio
async def test_the_receiving_territory_is_the_diplomats_own_and_derives_nothing(
    conn: AsyncConnection, places: None, account: Account, op: Operation
) -> None:
    fr = await get_territory_by_key(conn, "rigour", "fr")
    embassy = BodyWrite(
        label="Embassy in Paris",
        territory=ref("rigour", "de"),
        receiving_territory=ref("rigour", "fr"),
    )
    await write_body(conn, "wikidata", "Q20", embassy, op)
    data = PositionWrite(label="Ambassador", body=ref("wikidata", "Q20"))
    written, _ = await write_position(conn, "wikidata", "Q9", data, op)
    assert written.receiving_territory_id is None
    data = PositionWrite(receiving_territory=ref("rigour", "fr"))
    written, _ = await write_position(conn, "wikidata", "Q9", data, op)
    assert written.receiving_territory_id == fr.id
    facts = await facts_of(conn, "position", written.id)
    assert [str(f.value) for f in facts["country"]] == ["de"]
    listed, _ = await list_positions(conn, 10, 0, territories=[fr.id])
    assert listed == []


@pytest.mark.parametrize(
    ("namespace", "key", "country", "areas"),
    [
        ("geonames", "2867714", "de", ["Munich", "Bavaria"]),
        ("rigour", "de-by", "de", ["Bavaria"]),
        ("rigour", "de", "de", []),
    ],
    ids=["municipal", "regional with a code", "national"],
)
@pytest.mark.asyncio
async def test_country_and_area_facts_are_derived_from_the_territory(
    conn: AsyncConnection,
    places: None,
    account: Account,
    namespace: str,
    key: str,
    country: str,
    areas: list[str],
    op: Operation,
) -> None:
    keys = {"Munich": ("geonames", "2867714"), "Bavaria": ("rigour", "de-by")}

    async def territory_id(namespace: str, key: str) -> int:
        return (await get_territory_by_key(conn, namespace, key)).id

    async def derived(position_id: int) -> dict[str, list[tuple[str, str | None]]]:
        facts = (await read_position(conn, await get_position(conn, position_id))).facts
        found = {}
        for prop, rows in facts.items():
            assert all(r.rank == Rank.derived for r in rows)
            assert all((r.namespace, r.key) == ("ep", str(position_id)) for r in rows)
            found[prop] = [(r.value, r.original_value) for r in rows]
        return found

    async def expected(renamed: dict[str, str]) -> dict[str, list[tuple[str, str]]]:
        found = {
            "country": [(country, f"territory:{await territory_id('rigour', country)}")]
        }
        if areas:
            found["subnationalArea"] = [
                (
                    renamed.get(label, label),
                    f"territory:{await territory_id(*keys[label])}",
                )
                for label in areas
            ]
        return found

    data = PositionWrite(label="Mayor", territory=ref(namespace, key))
    written, _ = await write_position(conn, "wikidata", "Q9", data, op)
    assert await derived(written.id) == await expected({})
    before = await facts_of(conn, "position", written.id)
    kept, _ = await write_position(conn, "wikidata", "Q9", PositionWrite(), op)
    assert await facts_of(conn, "position", kept.id) == before
    await write_territory(conn, "rigour", "de-by", TerritoryWrite(label="Bayern"), op)
    assert await derived(written.id) == await expected({"Bavaria": "Bayern"})
    moved, _ = await write_position(
        conn, "wikidata", "Q9", PositionWrite(territory=ref("rigour", "fr")), op
    )
    fr = await territory_id("rigour", "fr")
    assert await derived(moved.id) == {"country": [("fr", f"territory:{fr}")]}


@pytest.mark.parametrize(
    ("label", "wanted_areas"),
    [
        (None, ["Munich", "Bavaria"]),
        ("Bayern", ["Munich", "Bayern"]),
        ("Munich", ["Munich"]),
    ],
    ids=[
        "retired by hand",
        "territory renamed outside a write",
        "a region named as its town gives the name once",
    ],
)
@pytest.mark.asyncio
async def test_reprocess_brings_derived_facts_in_line_with_the_territory(
    conn: AsyncConnection,
    places: None,
    label: str | None,
    wanted_areas: list[str],
    op: Operation,
) -> None:
    data = PositionWrite(label="Mayor", territory=ref("geonames", "2867714"))
    written, _ = await write_position(conn, "wikidata", "Q9", data, op)
    wanted = await facts_of(conn, "position", written.id)
    bavaria = await get_territory_by_key(conn, "rigour", "de-by")
    if label is None:
        await retire_facts(conn, op, [wanted["subnationalArea"][0].id])
    else:
        await update_resource(conn, territory_table, bavaria.id, {"label": label})
    assert await refresh_position_facts(conn) == 1
    facts = await facts_of(conn, "position", written.id)
    areas = [r.value for r in facts["subnationalArea"]]
    assert areas == wanted_areas
    assert {r.author for r in facts["subnationalArea"]} == {op.account.id}
    assert await refresh_position_facts(conn) == 0
