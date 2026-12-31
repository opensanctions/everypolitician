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
from cadre.logic import body as logic
from cadre.logic import term as terms
from cadre.logic.operation import commit
from cadre.model import Term, body_table
from cadre.shapes.body import BodyDetail, BodyHit, BodyRead, BodySplit, BodyWrite
from cadre.shapes.common import MergeWrite, Page, SortOrder
from cadre.shapes.reconcile import ReconcileQuery
from cadre.shapes.term import TermWrite

BODY_READ = requires(Resource.body, Action.read)
BODY_WRITE = requires(Resource.body, Action.write)

router = APIRouter(prefix="/bodies", tags=["Bodies"])


@router.get("", summary="List bodies", dependencies=[BODY_READ])
async def list_bodies(
    conn: ConnDep,
    limit: LimitQuery = 100,
    offset: OffsetQuery = 0,
    territory: Annotated[
        list[int] | None, Query(description="In any of these territories, by id")
    ] = None,
    body_type: Annotated[
        list[str] | None, Query(description="Of any of these body types")
    ] = None,
    parent: Annotated[
        list[int] | None, Query(description="Part of any of these bodies, by id")
    ] = None,
    aligned: Annotated[
        bool | None, Query(description="With a body type, or without one")
    ] = None,
    q: SearchQuery = None,
    sort: SortQuery = None,
    order: OrderQuery = SortOrder.asc,
) -> Page[BodyRead]:
    rows, total = await logic.list_bodies(
        conn,
        limit,
        offset,
        territories=territory,
        body_types=body_type,
        parents=parent,
        aligned=aligned,
        query=q,
        sort=sort,
        order=order,
    )
    results = await logic.read_bodies(conn, rows)
    return Page(results=results, total=total, limit=limit, offset=offset)


@router.post(
    "/_merge",
    summary="Merge bodies into one",
    description=MERGE_DESCRIPTION,
    dependencies=[BODY_WRITE],
)
async def merge_bodies(conn: ConnDep, op: OperationDep, data: MergeWrite) -> BodyDetail:
    body = await logic.merge_bodies(conn, data.records, op)
    await commit(conn, op)
    return await logic.read_body(conn, body)


@router.post(
    "/_reconcile",
    summary="Find bodies matching names and context",
    dependencies=[BODY_READ],
)
async def reconcile_bodies(conn: ConnDep, query: ReconcileQuery) -> Page[BodyHit]:
    results, total = await logic.reconcile_bodies(conn, query)
    return Page(results=results, total=total, limit=query.limit, offset=query.offset)


@router.post(
    "/{body_id}/_split",
    summary="Split records off a body",
    description=SPLIT_DESCRIPTION,
    status_code=status.HTTP_201_CREATED,
    responses={status.HTTP_200_OK: {"model": BodyDetail}},
    dependencies=[BODY_WRITE],
)
async def split_body(
    conn: ConnDep,
    op: OperationDep,
    body_id: int,
    data: BodySplit,
    request: Request,
    response: Response,
) -> BodyDetail:
    body = await logic.split_body(conn, body_id, data, op)
    await commit(conn, op)
    if data.into is not None:
        response.status_code = status.HTTP_200_OK
    response.headers["Location"] = request.app.url_path_for("get_body", body_id=body.id)
    return await logic.read_body(conn, body)


@router.get("/{body_id}", summary="Get a body by id", dependencies=[BODY_READ])
async def get_body(conn: ConnDep, body_id: int) -> BodyDetail:
    return await logic.read_body(conn, await logic.get_body(conn, body_id))


@router.get(
    "/r/{namespace}/{key}", summary="Get a body by record key", dependencies=[BODY_READ]
)
async def get_body_by_key(conn: ConnDep, namespace: str, key: str) -> BodyDetail:
    body = await logic.get_body_by_key(conn, namespace, key)
    return await logic.read_body(conn, body)


@router.patch(
    "/r/{namespace}/{key}",
    summary="Create or update a body by record key",
    responses={status.HTTP_201_CREATED: {"model": BodyDetail}},
    dependencies=[BODY_WRITE],
)
async def write_body(
    conn: ConnDep,
    namespace: str,
    key: str,
    data: BodyWrite,
    response: Response,
    op: OperationDep,
) -> BodyDetail:
    body, created = await logic.write_body(conn, namespace, key, data, op)
    await commit(conn, op)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return await logic.read_body(conn, body)


@router.post(
    "",
    summary="Create a body without a record key",
    description=CREATE_DESCRIPTION,
    status_code=status.HTTP_201_CREATED,
    dependencies=[BODY_WRITE, requires_user()],
)
async def create_body(conn: ConnDep, data: BodyWrite, op: OperationDep) -> BodyDetail:
    body, _ = await logic.write_body(conn, None, None, data, op)
    await commit(conn, op)
    return await logic.read_body(conn, body)


@router.delete(
    "/{body_id}",
    summary="Delete a body by id",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[BODY_WRITE, NOTE],
)
async def delete_body(conn: ConnDep, op: OperationDep, body_id: int) -> None:
    await logic.delete_body(conn, body_id, op)
    await commit(conn, op)


@router.delete(
    "/r/{namespace}/{key}",
    summary="Delete a body by record key",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[BODY_WRITE, NOTE],
)
async def delete_body_by_key(
    conn: ConnDep, op: OperationDep, namespace: str, key: str
) -> None:
    body = await logic.get_body_by_key(conn, namespace, key)
    await logic.delete_body(conn, body.id, op)
    await commit(conn, op)


@router.get("/{body_id}/terms", summary="List a body's terms", dependencies=[BODY_READ])
async def list_terms(conn: ConnDep, body_id: int) -> list[Term]:
    """The full legislative calendar, newest start first."""
    body = await logic.get_body(conn, body_id)
    return await terms.list_terms(conn, [body.id])


@router.post(
    "/{body_id}/terms",
    summary="Add a legislative term",
    status_code=status.HTTP_201_CREATED,
    dependencies=[BODY_WRITE],
)
async def add_term(
    conn: ConnDep, op: OperationDep, body_id: int, data: TermWrite
) -> Term:
    """A start month already held returns 409. A year-only start reserves the year.
    Terms are immutable. Delete and add to correct one. Existing tenures pick up
    calendar changes on reprocessing.
    """
    term = await terms.add_term(conn, body_id, data, op)
    await commit(conn, op)
    return term


@router.delete(
    "/{body_id}/terms/{term_id}",
    summary="Delete a legislative term",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[BODY_WRITE, NOTE],
)
async def delete_term(
    conn: ConnDep, op: OperationDep, body_id: int, term_id: int
) -> None:
    await terms.delete_term(conn, body_id, term_id, op)
    await commit(conn, op)


add_fact_routes(router, body_table)
add_history_route(router, body_table)
add_distinct_routes(router, body_table)
