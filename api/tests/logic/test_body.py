from datetime import UTC, datetime

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite, NotFound
from cadre.logic.body import (
    delete_body,
    get_body,
    get_body_by_key,
    list_bodies,
    read_body,
    refresh_body_statuses,
    write_body,
)
from cadre.logic.fact import facts_of
from cadre.logic.operation import Operation
from cadre.logic.retire import retire_facts
from cadre.logic.territory import (
    delete_territory,
    get_territory_by_key,
    write_territory,
)
from cadre.logic.types import write_body_type
from cadre.model import Account, Level, Status
from cadre.shapes.body import BodyWrite
from cadre.shapes.common import RecordRef
from cadre.shapes.fact import FactWrite
from cadre.shapes.territory import TerritoryWrite
from cadre.shapes.types import BodyTypeWrite


def ref(namespace: str, key: str) -> RecordRef:
    return RecordRef(namespace=namespace, key=key)


def body(label: str, territory: str = "de", **kwargs: object) -> BodyWrite:
    data: dict[str, object] = {"label": label, "territory": ref("rigour", territory)}
    data.update(kwargs)
    return BodyWrite.model_validate(data)


@pytest_asyncio.fixture
async def places(conn: AsyncConnection, op: Operation) -> None:
    for code in ("de", "fr"):
        data = TerritoryWrite(code=code, label=code, level=Level.national)
        await write_territory(conn, "rigour", code, data, op)
    for code in ("central_bank", "legislature"):
        await write_body_type(conn, code, BodyTypeWrite(label=code), op)


@pytest_asyncio.fixture
async def bodies(conn: AsyncConnection, places: None, op: Operation) -> None:
    for key, data in [
        ("Q1", body("Bundestag", body_type_code="legislature")),
        (
            "Q2",
            body(
                "Committee on Budgets",
                body_type_code="legislature",
                parent=ref("wikidata", "Q1"),
            ),
        ),
        ("Q3", body("Bundesbank", body_type_code="central_bank")),
        ("Q4", body("Banque de France", "fr", body_type_code="central_bank")),
        ("Q5", body("Unaligned", "fr")),
    ]:
        await write_body(conn, "wikidata", key, data, op)


@pytest.mark.asyncio
async def test_write_creates_then_updates_by_key(
    conn: AsyncConnection,
    places: None,
    op: Operation,
) -> None:
    de = await get_territory_by_key(conn, "rigour", "de")
    fr = await get_territory_by_key(conn, "rigour", "fr")
    created, is_new = await write_body(
        conn, "wikidata", "Q1", body("Bundesbank", body_type_code="central_bank"), op
    )
    assert is_new
    assert created.territory_id == de.id
    assert created.receiving_territory_id is None and created.parent_id is None
    assert created.status == Status.active
    read = await read_body(conn, created)
    assert {(r.namespace, r.key) for r in read.records} == {
        ("wikidata", "Q1"),
        ("ep", str(created.id)),
    }
    updated, is_new = await write_body(
        conn,
        "ep",
        str(created.id),
        body(
            "Deutsche Bundesbank",
            receiving_territory=ref("rigour", "fr"),
            expected_size=6,
        ),
        op,
    )
    assert not is_new and updated.id == created.id
    assert updated.label == "Deutsche Bundesbank"
    assert updated.territory_id == de.id
    assert updated.receiving_territory_id == fr.id and updated.expected_size == 6
    assert updated.body_type_code == "central_bank"
    assert await get_body(conn, created.id) == updated
    assert await get_body_by_key(conn, "wikidata", "Q1") == updated


@pytest.mark.parametrize(
    ("data", "loc"),
    [
        (body("X", "xx"), ("body", "territory")),
        (
            body("X", receiving_territory=ref("rigour", "xx")),
            ("body", "receiving_territory"),
        ),
        (body("X", parent=ref("wikidata", "Q999")), ("body", "parent")),
        (body("X", body_type_code="nothing"), ("body", "body_type_code")),
    ],
    ids=["territory", "receiving territory", "parent", "body type"],
)
@pytest.mark.asyncio
async def test_unknown_references_are_not_found(
    conn: AsyncConnection,
    places: None,
    data: BodyWrite,
    loc: tuple[str, ...],
    op: Operation,
) -> None:
    with pytest.raises(NotFound) as exc:
        await write_body(conn, "wikidata", "Q1", data, op)
    assert exc.value.loc == loc


@pytest.mark.parametrize("parent", ["Q1", "Q2"], ids=["itself", "its child"])
@pytest.mark.asyncio
async def test_body_cannot_be_its_own_ancestor(
    conn: AsyncConnection,
    bodies: None,
    parent: str,
    op: Operation,
) -> None:
    with pytest.raises(InvalidWrite) as exc:
        await write_body(
            conn,
            "wikidata",
            "Q1",
            body("Bundestag", parent=ref("wikidata", parent)),
            op,
        )
    assert exc.value.loc == ("body", "parent")


@pytest.mark.asyncio
async def test_delete_waits_for_child_bodies(
    conn: AsyncConnection,
    bodies: None,
    op: Operation,
) -> None:
    parent = await get_body_by_key(conn, "wikidata", "Q1")
    child = await get_body_by_key(conn, "wikidata", "Q2")
    with pytest.raises(InvalidWrite):
        await delete_body(conn, parent.id, op)
    fr = await get_territory_by_key(conn, "rigour", "fr")
    with pytest.raises(InvalidWrite):
        await delete_territory(conn, fr.id, op)
    await delete_body(conn, child.id, op)
    await delete_body(conn, parent.id, op)
    with pytest.raises(NotFound):
        await get_body_by_key(conn, "wikidata", "Q1")


@pytest.mark.parametrize(
    ("territories", "body_types", "parents", "aligned", "query", "expected"),
    [
        (None, None, None, None, None, ["Q1", "Q2", "Q3", "Q4", "Q5"]),
        (["de"], None, None, None, None, ["Q1", "Q2", "Q3"]),
        (["de", "fr"], ["central_bank"], None, None, None, ["Q3", "Q4"]),
        (["fr"], ["legislature"], None, None, None, []),
        (
            None,
            ["legislature", "central_bank"],
            None,
            None,
            None,
            ["Q1", "Q2", "Q3", "Q4"],
        ),
        (None, None, ["Q1"], None, None, ["Q2"]),
        (None, ["nothing"], None, None, None, []),
        (None, None, None, None, "bundes", ["Q1", "Q2", "Q3"]),
        (None, None, None, None, "Budgets", ["Q2"]),
        (["fr"], None, None, None, "central", ["Q4"]),
        (None, None, None, True, None, ["Q1", "Q2", "Q3", "Q4"]),
        (None, None, None, False, None, ["Q5"]),
    ],
)
@pytest.mark.asyncio
async def test_list_filters_by_territory_type_parent_alignment_and_search(
    conn: AsyncConnection,
    bodies: None,
    territories: list[str] | None,
    body_types: list[str] | None,
    parents: list[str] | None,
    aligned: bool | None,
    query: str | None,
    expected: list[str],
) -> None:
    territory_ids = None
    if territories is not None:
        territory_ids = [
            (await get_territory_by_key(conn, "rigour", t)).id for t in territories
        ]
    parent_ids = None
    if parents is not None:
        parent_ids = [(await get_body_by_key(conn, "wikidata", p)).id for p in parents]
    results, total = await list_bodies(
        conn,
        10,
        0,
        territories=territory_ids,
        body_types=body_types,
        parents=parent_ids,
        aligned=aligned,
        query=query,
    )
    keys = [(await get_body_by_key(conn, "wikidata", k)).id for k in expected]
    assert [b.id for b in results] == keys
    assert total == len(expected)


@pytest.mark.parametrize(
    ("label", "names", "picked"),
    [
        ("Bundesbank", [("Deutsche Bundesbank", "deu")], "Bundesbank"),
        (None, [("Deutsche Bundesbank", "deu"), ("Bundesbank", "eng")], "Bundesbank"),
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
    data = BodyWrite(label=label, territory=ref("rigour", "de"), facts=facts)
    if picked is None:
        with pytest.raises(InvalidWrite) as exc:
            await write_body(conn, "wikidata", "Q9", data, op)
        assert exc.value.loc == ("body", "label")
        return
    written, _ = await write_body(conn, "wikidata", "Q9", data, op)
    assert written.label == picked
    kept, _ = await write_body(conn, "wikidata", "Q9", BodyWrite(), op)
    assert kept.label == picked


@pytest.mark.parametrize(
    ("written", "dissolved", "status", "retired", "swept"),
    [
        (Status.active, "2020", Status.dissolved, Status.active, Status.dissolved),
        (Status.active, "2099", Status.active, Status.active, Status.dissolved),
        (
            Status.dissolved,
            "2099",
            Status.dissolved,
            Status.dissolved,
            Status.dissolved,
        ),
        (Status.dissolved, None, Status.dissolved, Status.dissolved, Status.dissolved),
        (
            Status.historical,
            "2020",
            Status.historical,
            Status.historical,
            Status.historical,
        ),
    ],
    ids=[
        "date passed",
        "date to come waits for reprocess",
        "written dissolved ahead of its date",
        "written dissolved without a date",
        "historical outranks dissolved",
    ],
)
@pytest.mark.asyncio
async def test_status_is_dissolved_while_a_picked_dissolution_date_has_passed(
    conn: AsyncConnection,
    places: None,
    account: Account,
    written: Status,
    dissolved: str | None,
    status: Status,
    retired: Status,
    swept: Status,
    op: Operation,
) -> None:
    facts = {"name": [FactWrite(value="Reichstag", lang="deu")]}
    if dissolved is not None:
        facts["dissolutionDate"] = [FactWrite(value=dissolved), FactWrite(value="1990")]
    data = body("Reichstag", status=written, facts=facts)
    created, _ = await write_body(conn, "wikidata", "Q9", data, op)
    assert created.status == status and created.dissolution_date == dissolved
    held = await facts_of(conn, "body", created.id)
    gone = held["dissolutionDate" if dissolved is not None else "name"]
    await retire_facts(conn, op, [fact.id for fact in gone])
    repicked = await get_body(conn, created.id)
    assert repicked.status == retired and repicked.dissolution_date is None
    again, _ = await write_body(conn, "wikidata", "Q9", BodyWrite(facts=facts), op)
    assert again.status == status and again.dissolution_date == dissolved
    await conn.commit()
    await refresh_body_statuses(conn, datetime(2100, 1, 1, tzinfo=UTC))
    assert (await get_body(conn, created.id)).status == swept
