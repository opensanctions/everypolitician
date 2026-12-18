from typing import Annotated

from fastapi import APIRouter, Query, status

from cadre.api.params import LimitQuery, OffsetQuery, OperationDep
from cadre.auth import requires
from cadre.authz import Action, Resource
from cadre.db import ConnDep
from cadre.logic import position_page as logic
from cadre.logic.operation import commit
from cadre.logic.position import get_position_by_key
from cadre.model import PageStatus, PositionPage
from cadre.shapes.common import Page
from cadre.shapes.position_page import PositionPageCreate, PositionPageWrite

POSITION_READ = requires(Resource.position, Action.read)
POSITION_WRITE = requires(Resource.position, Action.write)

router = APIRouter(tags=["Position pages"])


@router.get(
    "/position-pages", summary="List position pages", dependencies=[POSITION_READ]
)
async def list_pages(
    conn: ConnDep,
    limit: LimitQuery = 100,
    offset: OffsetQuery = 0,
    page_status: Annotated[
        list[PageStatus] | None,
        Query(alias="status", description="In any of these statuses"),
    ] = None,
) -> Page[PositionPage]:
    """The paged queue of the page workflow across every position."""
    results, total = await logic.list_pages(conn, limit, offset, statuses=page_status)
    return Page(results=results, total=total, limit=limit, offset=offset)


@router.get(
    "/positions/{position_id}/pages",
    summary="List a position's pages",
    dependencies=[POSITION_READ],
)
async def list_position_pages(conn: ConnDep, position_id: int) -> list[PositionPage]:
    return await logic.list_position_pages(conn, position_id)


@router.get(
    "/positions/r/{namespace}/{key}/pages",
    summary="List a position's pages by record key",
    dependencies=[POSITION_READ],
)
async def list_position_pages_by_key(
    conn: ConnDep, namespace: str, key: str
) -> list[PositionPage]:
    position = await get_position_by_key(conn, namespace, key)
    return await logic.list_position_pages(conn, position.id)


@router.post(
    "/positions/{position_id}/pages",
    summary="Add a page to a position",
    status_code=status.HTTP_201_CREATED,
    dependencies=[POSITION_WRITE],
)
async def create_page(
    conn: ConnDep, op: OperationDep, position_id: int, data: PositionPageCreate
) -> PositionPage:
    """A URL the position already has returns 409. There is no delete: a page that
    does not describe the position is set `rejected`, which keeps it out of the
    queue."""
    page = await logic.create_page(conn, position_id, data, op)
    await commit(conn, op)
    return page


@router.post(
    "/positions/r/{namespace}/{key}/pages",
    summary="Add a page to a position by record key",
    status_code=status.HTTP_201_CREATED,
    dependencies=[POSITION_WRITE],
)
async def create_page_by_key(
    conn: ConnDep,
    op: OperationDep,
    namespace: str,
    key: str,
    data: PositionPageCreate,
) -> PositionPage:
    position = await get_position_by_key(conn, namespace, key)
    page = await logic.create_page(conn, position.id, data, op)
    await commit(conn, op)
    return page


@router.patch(
    "/positions/{position_id}/pages/{page_id}",
    summary="Change a position's page",
    dependencies=[POSITION_WRITE],
)
async def update_page(
    conn: ConnDep,
    op: OperationDep,
    position_id: int,
    page_id: int,
    data: PositionPageWrite,
) -> PositionPage:
    """Change only the fields given; a URL another page of the position has returns
    409."""
    page = await logic.update_page(conn, position_id, page_id, data, op)
    await commit(conn, op)
    return page
