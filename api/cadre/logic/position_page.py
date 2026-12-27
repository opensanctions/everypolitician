"""Position pages: URLs that may describe a position, queued for reading."""

from sqlalchemy import ColumnElement, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.sql import func

from cadre.exc import Conflict, NotFound
from cadre.logic import coded
from cadre.logic.operation import Operation
from cadre.logic.position import get_position
from cadre.logic.record import mark_changed, page_resources
from cadre.model import PageStatus, PositionPage, position_page_table, position_table
from cadre.shapes.position_page import PositionPageCreate, PositionPageWrite


async def check_url_free(
    conn: AsyncConnection, position_id: int, url: str, page_id: int | None = None
) -> None:
    """Refuse a URL that another page of the position already has."""
    table = position_page_table
    stmt = select(table.c.id).where(
        table.c.position_id == position_id, table.c.url == url
    )
    held = await conn.scalar(stmt)
    if held is not None and held != page_id:
        raise Conflict(f"The position already has the page {url}", loc=("body", "url"))


async def create_page(
    conn: AsyncConnection, position_id: int, data: PositionPageCreate, op: Operation
) -> PositionPage:
    """Add a page to a position; the operation's account is its author."""
    position = await get_position(conn, position_id)
    columns = data.given(creating=True)
    await check_url_free(conn, position.id, columns["url"])
    table = position_page_table
    stmt = (
        insert(table)
        .values(position_id=position.id, author=op.account.id, **columns)
        .returning(table)
    )
    row = (await conn.execute(stmt)).one()._mapping
    await mark_changed(conn, position_table, [position.id])
    op.touch(position_table.name, position.id)
    return PositionPage(**row)


async def update_page(
    conn: AsyncConnection,
    position_id: int,
    page_id: int,
    data: PositionPageWrite,
    op: Operation,
) -> PositionPage:
    """Change the fields given of one of a position's pages, its URL included."""
    position = await get_position(conn, position_id)
    table = position_page_table
    match = [table.c.position_id == position.id, table.c.id == page_id]
    existing = (await conn.execute(select(table).where(*match))).one_or_none()
    if existing is None:
        raise NotFound(f"No page {page_id} on position {position.id}")
    columns = data.given(creating=False)
    if "url" in columns:
        await check_url_free(conn, position.id, columns["url"], page_id)
    stmt = (
        update(table)
        .where(*match)
        .values(**columns, updated_at=func.now())
        .returning(table)
    )
    row = (await conn.execute(stmt)).one()._mapping
    if coded.differs(existing._mapping, columns):
        await mark_changed(conn, position_table, [position.id])
        op.touch(position_table.name, position.id)
    return PositionPage(**row)


async def list_position_pages(
    conn: AsyncConnection, position_id: int
) -> list[PositionPage]:
    await get_position(conn, position_id)
    table = position_page_table
    stmt = select(table).where(table.c.position_id == position_id).order_by(table.c.id)
    return [PositionPage(**row._mapping) for row in await conn.execute(stmt)]


async def list_pages(
    conn: AsyncConnection,
    limit: int,
    offset: int,
    statuses: list[PageStatus] | None = None,
) -> tuple[list[PositionPage], int]:
    """List the pages of all positions, optionally only those in the given statuses.

    The agentic workflow reads candidates from here.
    """
    table = position_page_table
    conditions: list[ColumnElement[bool]] = []
    if statuses:
        conditions.append(table.c.status.in_([s.value for s in statuses]))
    rows, total = await page_resources(
        conn, table, conditions, limit=limit, offset=offset
    )
    return [PositionPage(**row) for row in rows], total
