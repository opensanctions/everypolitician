import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.authz import Authz
from cadre.exc import Conflict, InvalidWrite, NotFound
from cadre.logic.account import create_account
from cadre.logic.operation import Operation
from cadre.logic.position import delete_position, get_position_by_key, write_position
from cadre.logic.position_page import (
    create_page,
    list_pages,
    list_position_pages,
    update_page,
)
from cadre.logic.territory import write_territory
from cadre.model import Account, AccountKind, Level, PageStatus, PositionPage
from cadre.shapes.common import RecordRef
from cadre.shapes.position import PositionWrite
from cadre.shapes.position_page import PositionPageCreate, PositionPageWrite
from cadre.shapes.territory import TerritoryWrite


def page(**kwargs: object) -> PositionPageWrite:
    return PositionPageWrite.model_validate(kwargs)


async def position_id(conn: AsyncConnection, key: str) -> int:
    return (await get_position_by_key(conn, "wikidata", key)).id


async def create(
    conn: AsyncConnection, key: str, url: str, op: Operation, **kwargs: object
) -> PositionPage:
    data = PositionPageCreate.model_validate({"url": url, **kwargs})
    return await create_page(conn, await position_id(conn, key), data, op)


@pytest_asyncio.fixture
async def positions(conn: AsyncConnection, op: Operation) -> None:
    data = TerritoryWrite(code="de", label="Germany", level=Level.national)
    await write_territory(conn, "rigour", "de", data, op)
    territory = RecordRef(namespace="rigour", key="de")
    for key in ("Q1", "Q2"):
        position = PositionWrite(label=key, territory=territory)
        await write_position(conn, "wikidata", key, position, op)


@pytest_asyncio.fixture
async def pages(
    conn: AsyncConnection,
    positions: None,
    op: Operation,
) -> None:
    for key, url, status in [
        ("Q1", "https://a.example", PageStatus.candidate),
        ("Q1", "https://b.example", PageStatus.attached),
        ("Q2", "https://a.example", PageStatus.broken),
        ("Q2", "https://c.example", PageStatus.candidate),
    ]:
        await create(conn, key, url, op, status=status)


@pytest.mark.asyncio
async def test_create_needs_a_url_the_position_does_not_have(
    conn: AsyncConnection,
    positions: None,
    account: Account,
    op: Operation,
) -> None:
    created = await create(conn, "Q1", "https://a.example", op, method="search")
    assert created.status == PageStatus.candidate
    assert created.position_id == await position_id(conn, "Q1")
    assert created.author == account.id
    with pytest.raises(Conflict):
        await create(conn, "Q1", "https://a.example", op)
    other = await create(conn, "Q2", "https://a.example", op)
    assert other.id != created.id


@pytest.mark.asyncio
async def test_update_changes_the_fields_given_and_keeps_the_author(
    conn: AsyncConnection,
    positions: None,
    account: Account,
    op: Operation,
) -> None:
    created = await create(conn, "Q1", "https://a.example", op, method="search")
    await create(conn, "Q1", "https://b.example", op)
    q1 = created.position_id
    other_account, _ = await create_account(
        conn, AccountKind.job, "other", None, ["admin"]
    )
    other_op = Operation(other_account, Authz(other_account), "test")
    moved = await update_page(
        conn, q1, created.id, page(url="https://c.example", status="attached"), other_op
    )
    assert (moved.id, moved.url, moved.status) == (
        created.id,
        "https://c.example",
        PageStatus.attached,
    )
    assert moved.method == "search"
    assert moved.author == account.id
    reset = await update_page(
        conn, q1, created.id, page(url="https://c.example", status=None), op
    )
    assert reset.status == PageStatus.candidate
    with pytest.raises(Conflict):
        await update_page(conn, q1, created.id, page(url="https://b.example"), op)
    with pytest.raises(InvalidWrite):
        await update_page(conn, q1, created.id, page(url=None), op)
    with pytest.raises(NotFound):
        q2 = await position_id(conn, "Q2")
        await update_page(conn, q2, created.id, page(method="x"), op)


@pytest.mark.asyncio
async def test_page_changes_mark_the_position_changed(
    conn: AsyncConnection,
    positions: None,
    account: Account,
    op: Operation,
) -> None:
    await conn.commit()
    before = (await get_position_by_key(conn, "wikidata", "Q1")).changed_at
    created = await create(conn, "Q1", "https://a.example", op)
    await conn.commit()
    added = (await get_position_by_key(conn, "wikidata", "Q1")).changed_at
    assert added > before
    q1, url = created.position_id, created.url
    await update_page(conn, q1, created.id, page(url=url), op)
    await conn.commit()
    assert (await get_position_by_key(conn, "wikidata", "Q1")).changed_at == added
    await update_page(conn, q1, created.id, page(status="broken"), op)
    await conn.commit()
    assert (await get_position_by_key(conn, "wikidata", "Q1")).changed_at > added


@pytest.mark.asyncio
async def test_pages_belong_to_a_known_position(
    conn: AsyncConnection,
    positions: None,
    account: Account,
    op: Operation,
) -> None:
    with pytest.raises(NotFound):
        await create_page(conn, 999, PositionPageCreate(url="https://a.example"), op)
    with pytest.raises(NotFound):
        await update_page(conn, 999, 1, page(method="x"), op)
    with pytest.raises(NotFound):
        await list_position_pages(conn, 999)


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [
        (None, ["a", "b", "a", "c"]),
        ([PageStatus.candidate], ["a", "c"]),
        ([PageStatus.attached, PageStatus.broken], ["b", "a"]),
        ([PageStatus.rejected], []),
    ],
)
@pytest.mark.asyncio
async def test_queue_filters_by_status(
    conn: AsyncConnection,
    pages: None,
    statuses: list[PageStatus] | None,
    expected: list[str],
) -> None:
    results, total = await list_pages(conn, 10, 0, statuses)
    assert [p.url for p in results] == [f"https://{e}.example" for e in expected]
    assert total == len(expected)


@pytest.mark.asyncio
async def test_pages_go_with_their_position(
    conn: AsyncConnection, pages: None, op: Operation
) -> None:
    q1 = await get_position_by_key(conn, "wikidata", "Q1")
    q2 = await get_position_by_key(conn, "wikidata", "Q2")
    assert [p.url for p in await list_position_pages(conn, q1.id)] == [
        "https://a.example",
        "https://b.example",
    ]
    await delete_position(conn, q1.id, op)
    results, total = await list_pages(conn, 10, 0)
    assert total == 2
    assert {p.position_id for p in results} == {q2.id}
