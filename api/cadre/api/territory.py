from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status

from cadre.api.audit import add_history_route
from cadre.api.distinct import add_distinct_routes
from cadre.api.fact import add_fact_routes
from cadre.api.params import (
    CREATE_DESCRIPTION,
    MERGE_DESCRIPTION,
    NOTE,
    SPLIT_DESCRIPTION,
    LimitQuery,
    OffsetQuery,
    OperationDep,
    OrderQuery,
    SearchQuery,
    SortQuery,
)
from cadre.auth import requires, requires_user
from cadre.authz import Action, Resource
from cadre.db import ConnDep
from cadre.logic import territory as logic
from cadre.logic.operation import commit
from cadre.model import Level, territory_table
from cadre.shapes.common import MergeWrite, Page, SortOrder
from cadre.shapes.reconcile import ReconcileQuery
from cadre.shapes.territory import (
    TerritoryDetail,
    TerritoryHit,
    TerritoryRead,
    TerritorySplit,
    TerritoryWrite,
)

TERRITORY_READ = requires(Resource.territory, Action.read)
TERRITORY_WRITE = requires(Resource.territory, Action.write)

router = APIRouter(prefix="/territories", tags=["Territories"])


@router.get("", summary="List territories", dependencies=[TERRITORY_READ])
async def list_territories(
    conn: ConnDep,
    limit: LimitQuery = 100,
    offset: OffsetQuery = 0,
    level: Annotated[
        list[Level] | None, Query(description="At any of these levels")
    ] = None,
    parent: Annotated[
        list[int] | None,
        Query(description="Directly below any of these territories, by id"),
    ] = None,
    q: SearchQuery = None,
    sort: SortQuery = None,
    order: OrderQuery = SortOrder.asc,
) -> Page[TerritoryRead]:
    rows, total = await logic.list_territories(
        conn,
        limit,
        offset,
        levels=level,
        parents=parent,
        query=q,
        sort=sort,
        order=order,
    )
    results = await logic.read_territories(conn, rows)
    return Page(results=results, total=total, limit=limit, offset=offset)


@router.get(
    "/_levels", summary="List the levels of government", dependencies=[TERRITORY_READ]
)
async def list_levels() -> list[Level]:
    """List the levels a territory may have, from the widest down: a territory's
    level is never above its parent's."""
    return list(Level)


@router.post(
    "/_merge",
    summary="Merge territories into one",
    description=MERGE_DESCRIPTION,
    dependencies=[TERRITORY_WRITE],
)
async def merge_territories(
    conn: ConnDep, op: OperationDep, data: MergeWrite
) -> TerritoryDetail:
    territory = await logic.merge_territories(conn, data.records, op)
    await commit(conn, op)
    return await logic.read_territory(conn, territory)


@router.post(
    "/_reconcile",
    summary="Find territories matching names and context",
    dependencies=[TERRITORY_READ],
)
async def reconcile_territories(
    conn: ConnDep, query: ReconcileQuery
) -> Page[TerritoryHit]:
    results, total = await logic.reconcile_territories(conn, query)
    return Page(results=results, total=total, limit=query.limit, offset=query.offset)


@router.post(
    "/{territory_id}/_split",
    summary="Split records off a territory",
    description=SPLIT_DESCRIPTION,
    status_code=status.HTTP_201_CREATED,
    responses={status.HTTP_200_OK: {"model": TerritoryDetail}},
    dependencies=[TERRITORY_WRITE],
)
async def split_territory(
    conn: ConnDep,
    op: OperationDep,
    territory_id: int,
    data: TerritorySplit,
    request: Request,
    response: Response,
) -> TerritoryDetail:
    territory = await logic.split_territory(conn, territory_id, data, op)
    await commit(conn, op)
    if data.into is not None:
        response.status_code = status.HTTP_200_OK
    response.headers["Location"] = request.app.url_path_for(
        "get_territory", territory_id=territory.id
    )
    return await logic.read_territory(conn, territory)


@router.get(
    "/{territory_id}", summary="Get a territory by id", dependencies=[TERRITORY_READ]
)
async def get_territory(conn: ConnDep, territory_id: int) -> TerritoryDetail:
    territory = await logic.get_territory(conn, territory_id)
    return await logic.read_territory(conn, territory)


@router.get(
    "/r/{namespace}/{key}",
    summary="Get a territory by record key",
    dependencies=[TERRITORY_READ],
)
async def get_territory_by_key(
    conn: ConnDep, namespace: str, key: str
) -> TerritoryDetail:
    territory = await logic.get_territory_by_key(conn, namespace, key)
    return await logic.read_territory(conn, territory)


@router.patch(
    "/r/{namespace}/{key}",
    summary="Create or update a territory by record key",
    responses={status.HTTP_201_CREATED: {"model": TerritoryDetail}},
    dependencies=[TERRITORY_WRITE],
)
async def write_territory(
    conn: ConnDep,
    namespace: str,
    key: str,
    data: TerritoryWrite,
    response: Response,
    op: OperationDep,
) -> TerritoryDetail:
    territory, created = await logic.write_territory(conn, namespace, key, data, op)
    await commit(conn, op)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return await logic.read_territory(conn, territory)


@router.post(
    "",
    summary="Create a territory without a record key",
    description=CREATE_DESCRIPTION,
    status_code=status.HTTP_201_CREATED,
    dependencies=[TERRITORY_WRITE, requires_user()],
)
async def create_territory(
    conn: ConnDep, data: TerritoryWrite, op: OperationDep
) -> TerritoryDetail:
    territory, _ = await logic.write_territory(conn, None, None, data, op)
    await commit(conn, op)
    return await logic.read_territory(conn, territory)


@router.delete(
    "/{territory_id}",
    summary="Delete a territory by id",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[TERRITORY_WRITE, NOTE],
)
async def delete_territory(conn: ConnDep, op: OperationDep, territory_id: int) -> None:
    await logic.delete_territory(conn, territory_id, op)
    await commit(conn, op)


@router.delete(
    "/r/{namespace}/{key}",
    summary="Delete a territory by record key",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[TERRITORY_WRITE, NOTE],
)
async def delete_territory_by_key(
    conn: ConnDep, op: OperationDep, namespace: str, key: str
) -> None:
    territory = await logic.get_territory_by_key(conn, namespace, key)
    await logic.delete_territory(conn, territory.id, op)
    await commit(conn, op)


add_fact_routes(router, territory_table)
add_history_route(router, territory_table)
add_distinct_routes(router, territory_table)
