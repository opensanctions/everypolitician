from datetime import UTC, datetime

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite, NotFound
from cadre.logic.operation import Operation
from cadre.logic.territory import (
    delete_territory,
    expand_territories,
    get_territory,
    get_territory_by_key,
    list_territories,
    read_territory,
    territories_below,
    write_territory,
)
from cadre.model import Level, Status, territory_table
from cadre.shapes.common import ListSort, RecordRef, SortOrder
from cadre.shapes.fact import FactWrite
from cadre.shapes.reconcile import TerritoryScope
from cadre.shapes.territory import TerritoryWrite


def germany(**kwargs: object) -> TerritoryWrite:
    data: dict[str, object] = {
        "code": "de",
        "label": "Germany",
        "level": Level.national,
    }
    data.update(kwargs)
    return TerritoryWrite.model_validate(data)


def ref(namespace: str, key: str) -> RecordRef:
    return RecordRef(namespace=namespace, key=key)


@pytest.mark.asyncio
async def test_write_creates_territory_with_its_records(
    conn: AsyncConnection, op: Operation
) -> None:
    territory, created = await write_territory(conn, "rigour", "de", germany(), op)
    assert created
    assert territory.code == "de"
    assert territory.status == Status.active
    read = await read_territory(conn, territory)
    assert {(r.namespace, r.key) for r in read.records} == {
        ("rigour", "de"),
        ("ep", str(territory.id)),
    }
    assert await get_territory(conn, territory.id) == territory
    assert await get_territory_by_key(conn, "rigour", "de") == territory
    assert await get_territory_by_key(conn, "ep", str(territory.id)) == territory


@pytest.mark.asyncio
async def test_write_updates_the_territory_holding_the_key(
    conn: AsyncConnection,
    op: Operation,
) -> None:
    first, _ = await write_territory(conn, "rigour", "de", germany(), op)
    second, created = await write_territory(
        conn,
        "rigour",
        "de",
        germany(label="Deutschland", is_country=True, population=83_000_000),
        op,
    )
    assert not created
    assert second.id == first.id
    assert second.label == "Deutschland"
    assert second.is_country is True
    assert second.population == 83_000_000
    assert (await list_territories(conn, 10, 0))[1] == 1


@pytest.mark.asyncio
async def test_ep_keys_address_existing_ids_only(
    conn: AsyncConnection, op: Operation
) -> None:
    territory, _ = await write_territory(conn, "rigour", "de", germany(), op)
    updated, created = await write_territory(
        conn, "ep", str(territory.id), germany(label="Deutschland"), op
    )
    assert not created and updated.id == territory.id
    with pytest.raises(NotFound):
        await write_territory(conn, "ep", "999", germany(), op)


@pytest.mark.asyncio
async def test_parent_is_resolved_by_record(
    conn: AsyncConnection, op: Operation
) -> None:
    de, _ = await write_territory(conn, "rigour", "de", germany(), op)
    bw = TerritoryWrite(
        code="de-bw",
        label="Baden-Württemberg",
        level=Level.regional,
        parent=ref("rigour", "de"),
    )
    territory, _ = await write_territory(conn, "rigour", "de-bw", bw, op)
    assert territory.parent_id == de.id
    with pytest.raises(NotFound) as missing:
        await write_territory(
            conn, "rigour", "fr", germany(code="fr", parent=ref("rigour", "xx")), op
        )
    assert missing.value.loc == ("body", "parent")
    for parent in ("de", "de-bw"):
        with pytest.raises(InvalidWrite) as own:
            data = germany(parent=ref("rigour", parent))
            await write_territory(conn, "rigour", "de", data, op)
        assert own.value.loc == ("body", "parent")


@pytest.mark.asyncio
async def test_same_as_attaches_records_and_merges_their_holders(
    conn: AsyncConnection,
    op: Operation,
) -> None:
    data = germany(same_as=[ref("wikidata", "Q183"), ref("geonames", "2921044")])
    territory, _ = await write_territory(conn, "rigour", "de", data, op)
    assert await get_territory_by_key(conn, "wikidata", "Q183") == territory
    assert await get_territory_by_key(conn, "geonames", "2921044") == territory
    attached, created = await write_territory(
        conn, "wikidata", "Q2", germany(code=None, same_as=[ref("rigour", "de")]), op
    )
    assert not created and attached.id == territory.id
    await write_territory(conn, "rigour", "eu", germany(code="eu", label="EU"), op)
    data = germany(code=None, label="DE", parent=ref("rigour", "eu"))
    await write_territory(conn, "wikidata", "Q3", data, op)
    merged, created = await write_territory(
        conn, "rigour", "de", germany(same_as=[ref("wikidata", "Q3")]), op
    )
    assert not created and merged.id == territory.id
    assert await get_territory_by_key(conn, "wikidata", "Q3") == merged
    with pytest.raises(InvalidWrite):
        await write_territory(
            conn,
            "rigour",
            "fr",
            germany(code="fr", same_as=[ref("wikidata", "183")]),
            op,
        )


@pytest.mark.asyncio
async def test_code_is_unique(conn: AsyncConnection, op: Operation) -> None:
    await write_territory(conn, "rigour", "de", germany(), op)
    with pytest.raises(InvalidWrite) as info:
        await write_territory(conn, "rigour", "fr", germany(), op)
    assert info.value.loc == ("body", "code")
    territory, _ = await write_territory(conn, "rigour", "fr", germany(code=None), op)
    assert territory.code is None


@pytest.mark.asyncio
async def test_key_format_is_checked_on_write(
    conn: AsyncConnection, op: Operation
) -> None:
    with pytest.raises(InvalidWrite) as info:
        await write_territory(conn, "Rigour", "de", germany(), op)
    assert info.value.loc == ("path",)


@pytest.mark.asyncio
async def test_unknown_territory_is_not_found(conn: AsyncConnection) -> None:
    with pytest.raises(NotFound):
        await get_territory(conn, 999)
    with pytest.raises(NotFound):
        await get_territory_by_key(conn, "rigour", "xx")


@pytest.mark.parametrize(
    ("sort", "order", "expected"),
    [
        (None, SortOrder.asc, ["fr", "at"]),
        (ListSort.changed, SortOrder.desc, ["de", "at"]),
        (ListSort.changed, SortOrder.asc, ["de", "fr"]),
        (ListSort.created, SortOrder.desc, ["de", "fr"]),
        (ListSort.created, SortOrder.asc, ["at", "de"]),
        (ListSort.label, SortOrder.asc, ["fr", "de"]),
        (ListSort.label, SortOrder.desc, ["fr", "at"]),
    ],
    ids=[
        "id",
        "changed newest first",
        "changed oldest first",
        "created ties by label",
        "created ties by label either way",
        "label A to Z",
        "label Z to A",
    ],
)
@pytest.mark.asyncio
async def test_list_pages_in_the_chosen_order(
    conn: AsyncConnection,
    op: Operation,
    sort: ListSort | None,
    order: SortOrder,
    expected: list[str],
) -> None:
    for code, label, created, changed in [
        ("de", "Germany", 2, 2),
        ("fr", "France", 1, 3),
        ("at", "Austria", 2, 1),
    ]:
        await write_territory(conn, "rigour", code, germany(code=code, label=label), op)
        await conn.execute(
            update(territory_table)
            .where(territory_table.c.code == code)
            .values(
                created_at=datetime(2026, 1, created, tzinfo=UTC),
                changed_at=datetime(2026, 1, changed, tzinfo=UTC),
            )
        )
    rows, total = await list_territories(
        conn, limit=2, offset=1, sort=sort, order=order
    )
    assert total == 3
    assert [r.code for r in rows] == expected


@pytest.mark.parametrize(
    ("levels", "parents", "query", "expected"),
    [
        (None, None, None, ["de", "fr", "de-bw", "de-by"]),
        ([Level.regional], None, None, ["de-bw", "de-by"]),
        ([Level.national, Level.regional], None, None, ["de", "fr", "de-bw", "de-by"]),
        (None, ["de"], None, ["de-bw", "de-by"]),
        (None, ["fr"], None, []),
        ([Level.national], ["de"], None, []),
        (None, None, "bav", ["de-by"]),
        (None, None, "Q985", ["de-bw"]),
        ([Level.national], None, "germany", ["de"]),
        (None, None, "!!", ["de", "fr", "de-bw", "de-by"]),
    ],
    ids=[
        "all",
        "one level",
        "two levels widen",
        "children of a parent",
        "parent without children",
        "level and parent narrow",
        "name prefix",
        "record key",
        "search and level narrow",
        "search with nothing to search for",
    ],
)
@pytest.mark.asyncio
async def test_list_filters_by_level_parent_and_search(
    conn: AsyncConnection,
    op: Operation,
    levels: list[Level] | None,
    parents: list[str] | None,
    query: str | None,
    expected: list[str],
) -> None:
    await write_territory(conn, "rigour", "de", germany(), op)
    await write_territory(conn, "rigour", "fr", germany(code="fr", label="France"), op)
    for code, label, same_as in [
        ("de-bw", "Baden-Württemberg", [ref("wikidata", "Q985")]),
        ("de-by", "Bavaria", []),
    ]:
        data = germany(
            code=code,
            label=label,
            level=Level.regional,
            parent=ref("rigour", "de"),
            same_as=same_as,
        )
        await write_territory(conn, "rigour", code, data, op)
    parent_ids = None
    if parents is not None:
        parent_ids = [
            (await get_territory_by_key(conn, "rigour", p)).id for p in parents
        ]
    rows, total = await list_territories(
        conn, 10, 0, levels=levels, parents=parent_ids, query=query
    )
    assert [r.code for r in rows] == expected
    assert total == len(expected)


@pytest.mark.asyncio
async def test_changed_at_moves_on_new_values_and_records(
    conn: AsyncConnection,
    op: Operation,
) -> None:
    first, _ = await write_territory(conn, "rigour", "de", germany(), op)
    await conn.commit()
    same, _ = await write_territory(conn, "rigour", "de", germany(), op)
    await conn.commit()
    assert same.updated_at > first.updated_at
    assert same.changed_at == first.changed_at
    relabeled, _ = await write_territory(conn, "rigour", "de", germany(label="DE"), op)
    await conn.commit()
    assert relabeled.changed_at > same.changed_at
    data = germany(label="DE", same_as=[ref("wikidata", "Q183")])
    linked, _ = await write_territory(conn, "rigour", "de", data, op)
    await conn.commit()
    assert linked.changed_at > relabeled.changed_at
    again, _ = await write_territory(conn, "rigour", "de", data, op)
    assert again.changed_at == linked.changed_at


@pytest.mark.asyncio
async def test_delete_frees_the_keys_unless_referred_to(
    conn: AsyncConnection, op: Operation
) -> None:
    de, _ = await write_territory(
        conn, "rigour", "de", germany(same_as=[ref("wikidata", "Q183")]), op
    )
    bw_data = germany(code="de-bw", parent=ref("rigour", "de"))
    bw, _ = await write_territory(conn, "rigour", "de-bw", bw_data, op)
    with pytest.raises(InvalidWrite):
        await delete_territory(conn, de.id, op)
    await delete_territory(conn, bw.id, op)
    await delete_territory(conn, de.id, op)
    with pytest.raises(NotFound):
        await get_territory(conn, de.id)
    with pytest.raises(NotFound):
        await get_territory_by_key(conn, "wikidata", "Q183")
    with pytest.raises(NotFound):
        await delete_territory(conn, de.id, op)
    again, created = await write_territory(conn, "rigour", "de", germany(), op)
    assert created and again.id != de.id


@pytest.mark.asyncio
async def test_write_changes_only_the_given_fields(
    conn: AsyncConnection, op: Operation
) -> None:
    await write_territory(
        conn,
        "rigour",
        "de",
        germany(population=83_000_000, status=Status.dissolved),
        op,
    )
    kept, _ = await write_territory(
        conn, "rigour", "de", TerritoryWrite(label="Deutschland"), op
    )
    assert kept.label == "Deutschland"
    assert kept.population == 83_000_000 and kept.status == Status.dissolved
    reset, _ = await write_territory(
        conn, "rigour", "de", TerritoryWrite(population=None, status=None), op
    )
    assert reset.population is None and reset.status == Status.active
    assert reset.label == "Deutschland"
    with pytest.raises(InvalidWrite) as nulled:
        await write_territory(conn, "rigour", "de", TerritoryWrite(label=None), op)
    assert nulled.value.loc == ("body", "label")
    with pytest.raises(InvalidWrite) as missing:
        await write_territory(conn, "rigour", "fr", TerritoryWrite(label="France"), op)
    assert missing.value.loc == ("body", "level")


@pytest.mark.parametrize(
    ("label", "names", "picked"),
    [
        ("France", [("République française", "fra")], "France"),
        (None, [("République française", "fra"), ("France", "eng")], "France"),
        (None, [], None),
    ],
    ids=["explicit label", "picked from names", "none"],
)
@pytest.mark.asyncio
async def test_label_is_picked_from_names_only_when_missing(
    conn: AsyncConnection,
    label: str | None,
    names: list[tuple[str, str]],
    picked: str | None,
    op: Operation,
) -> None:
    facts = {"name": [FactWrite(value=v, lang=lang) for v, lang in names]}
    data = TerritoryWrite(label=label, level=Level.national, facts=facts)
    if picked is None:
        with pytest.raises(InvalidWrite) as exc:
            await write_territory(conn, "rigour", "fr", data, op)
        assert exc.value.loc == ("body", "label")
        return
    written, _ = await write_territory(conn, "rigour", "fr", data, op)
    assert written.label == picked
    kept, _ = await write_territory(conn, "rigour", "fr", TerritoryWrite(), op)
    assert kept.label == picked


@pytest.mark.parametrize(
    ("namespace", "key", "parent", "level", "fits"),
    [
        ("wikidata", "Q1", None, Level.regional, False),
        ("wikidata", "Q1", ref("rigour", "de"), Level.regional, True),
        ("wikidata", "Q1", ref("wikidata", "Q2"), Level.municipal, True),
        ("rigour", "atlantis", None, Level.national, False),
        ("rigour", "fr", None, Level.national, True),
        ("wikidata", "Q1", ref("rigour", "de"), Level.national, True),
        ("wikidata", "Q1", ref("rigour", "de"), Level.municipal, True),
        ("wikidata", "Q1", ref("wikidata", "Q2"), Level.national, False),
    ],
    ids=[
        "no parent",
        "rigour parent",
        "rigour grandparent",
        "unknown to rigour",
        "root",
        "same level as parent",
        "level skipped",
        "above parent",
    ],
)
@pytest.mark.asyncio
async def test_every_territory_fits_its_place_in_the_hierarchy(
    conn: AsyncConnection,
    namespace: str,
    key: str,
    parent: RecordRef | None,
    level: Level,
    fits: bool,
    op: Operation,
) -> None:
    await write_territory(conn, "rigour", "de", germany(), op)
    bw = germany(
        code=None,
        label="Baden-Württemberg",
        level=Level.regional,
        parent=ref("rigour", "de"),
    )
    await write_territory(conn, "wikidata", "Q2", bw, op)
    data = germany(code=None, label="X", level=level, parent=parent)
    if fits:
        await write_territory(conn, namespace, key, data, op)
        await conn.commit()
        with pytest.raises(InvalidWrite) as lowered:
            data = TerritoryWrite(level=Level.municipal)
            await write_territory(conn, "rigour", "de", data, op)
        assert lowered.value.loc == ("body", "level")
        await conn.rollback()
        with pytest.raises(InvalidWrite) as reset:
            await write_territory(
                conn, "wikidata", "Q2", TerritoryWrite(parent=None), op
            )
        assert reset.value.loc == ("body", "parent")
    else:
        with pytest.raises(InvalidWrite) as unfit:
            await write_territory(conn, namespace, key, data, op)
        assert unfit.value.loc == ("body", "parent")


@pytest.mark.asyncio
async def test_territories_below_and_expansion_walk_the_hierarchy(
    conn: AsyncConnection,
    op: Operation,
) -> None:
    chain = [("de", None), ("de-by", "de"), ("de-by-m", "de-by"), ("de-bw", "de")]
    ids: dict[str, int] = {}
    for code, parent in chain:
        data = TerritoryWrite(
            code=code,
            label=code,
            level=Level.national if parent is None else Level.regional,
            parent=None
            if parent is None
            else RecordRef(namespace="rigour", key=parent),
        )
        written, _ = await write_territory(conn, "rigour", code, data, op)
        ids[code] = written.id
    assert await territories_below(conn, ids["de"]) == {
        ids["de-by"],
        ids["de-by-m"],
        ids["de-bw"],
    }
    assert await territories_below(conn, ids["de-by-m"]) == set()
    below = await expand_territories(conn, [ids["de-by"]], TerritoryScope.below)
    assert below == {ids["de-by"], ids["de-by-m"]}
    chained = await expand_territories(conn, [ids["de-by"]], TerritoryScope.chain)
    assert chained == {ids["de"], ids["de-by"], ids["de-by-m"]}
    assert await expand_territories(conn, [], TerritoryScope.chain) == set()


@pytest.mark.parametrize(
    ("status", "date"),
    [(Status.active, "2018"), (Status.dissolved, "in 2018")],
    ids=["still in use", "not a date"],
)
@pytest.mark.asyncio
async def test_a_dissolution_date_is_a_partial_date_on_a_dissolved_territory(
    conn: AsyncConnection, op: Operation, status: Status, date: str
) -> None:
    await write_territory(conn, "rigour", "de", germany(), op)
    with pytest.raises(InvalidWrite) as refused:
        wrong = TerritoryWrite(status=status, dissolution_date=date)
        await write_territory(conn, "rigour", "de", wrong, op)
    assert refused.value.loc == ("body", "dissolution_date")
    gone = TerritoryWrite(status=Status.dissolved, dissolution_date="2018-12")
    await write_territory(conn, "rigour", "de", gone, op)
    revived, _ = await write_territory(
        conn, "rigour", "de", TerritoryWrite(status=Status.active), op
    )
    assert revived.dissolution_date is None
