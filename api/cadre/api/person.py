from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.api.audit import add_history_route
from cadre.api.distinct import add_distinct_routes
from cadre.api.fact import add_fact_routes
from cadre.api.params import (
    CREATE_DESCRIPTION,
    MERGE_DESCRIPTION,
    NOTE,
    SPLIT_DESCRIPTION,
    AsOfQuery,
    LimitQuery,
    OffsetQuery,
    OperationDep,
    OrderQuery,
    SearchQuery,
    SortQuery,
)
from cadre.auth import AuthzDep, requires, requires_user
from cadre.authz import Action, Authz, Resource
from cadre.db import ConnDep
from cadre.logic import exposure, removal
from cadre.logic import person as logic
from cadre.logic.operation import commit
from cadre.model import Person, PersonStatus, person_table
from cadre.shapes.common import MergeWrite, Page, SortOrder
from cadre.shapes.exposure import PersonExposure
from cadre.shapes.person import (
    PersonDetail,
    PersonHit,
    PersonRead,
    PersonSplit,
    PersonWrite,
)
from cadre.shapes.reconcile import ReconcileQuery

PERSON_READ = requires(Resource.person, Action.read)
PERSON_WRITE = requires(Resource.person, Action.write)
PERSON_REMOVE = requires(Resource.person, Action.remove)

router = APIRouter(prefix="/persons", tags=["Persons"])


async def answer(conn: AsyncConnection, authz: Authz, person: Person) -> PersonDetail:
    """Build the person read a caller may see: only id, status and records of a
    restricted person for a caller who may not decide about them."""
    if not removal.withheld(authz, person):
        return await logic.read_person(conn, person)
    read = removal.redact((await logic.read_persons(conn, [person]))[0])
    return PersonDetail(**read.model_dump(), facts={})


@router.get("", summary="List persons", dependencies=[PERSON_READ])
async def list_persons(
    conn: ConnDep,
    authz: AuthzDep,
    limit: LimitQuery = 100,
    offset: OffsetQuery = 0,
    q: SearchQuery = None,
    person_status: Annotated[
        list[PersonStatus] | None,
        Query(alias="status", description="In any of these statuses"),
    ] = None,
    territory: Annotated[
        list[int] | None,
        Query(
            description=(
                "Held a position in, or is a national or citizen of, any of these "
                "territories or below them, by id, as the reconcile index records it"
            )
        ),
    ] = None,
    sort: SortQuery = None,
    order: OrderQuery = SortOrder.asc,
) -> Page[PersonRead]:
    """Restricted persons are listed only to callers who may decide about them."""
    withhold = not authz.can(Resource.person, Action.remove)
    rows, total = await logic.list_persons(
        conn,
        limit,
        offset,
        withhold_restricted=withhold,
        query=q,
        statuses=person_status,
        territories=territory,
        sort=sort,
        order=order,
    )
    results = await logic.read_persons(conn, rows)
    return Page(results=results, total=total, limit=limit, offset=offset)


@router.post(
    "/_merge",
    summary="Merge persons into one",
    description=MERGE_DESCRIPTION,
    dependencies=[PERSON_WRITE],
)
async def merge_persons(
    conn: ConnDep, op: OperationDep, data: MergeWrite
) -> PersonDetail:
    person = await logic.merge_persons(conn, data.records, op)
    await commit(conn, op)
    return await logic.read_person(conn, person)


@router.post(
    "/_reconcile",
    summary="Find persons matching names and context",
    dependencies=[PERSON_READ],
)
async def reconcile_persons(
    conn: ConnDep, authz: AuthzDep, query: ReconcileQuery
) -> Page[PersonHit]:
    """A restricted person is a hit for every caller, so that new data lands on
    them, but shows only id, status and records to one who may not decide."""
    results, total = await logic.reconcile_persons(conn, query)
    results = [
        removal.redact(hit) if removal.withheld(authz, hit) else hit for hit in results
    ]
    return Page(results=results, total=total, limit=query.limit, offset=query.offset)


@router.get(
    "/{person_id}/exposure",
    summary="The regimes that apply to a person on a day, and whether their data is held",
    dependencies=[PERSON_READ],
)
async def person_exposure(
    conn: ConnDep,
    authz: AuthzDep,
    person_id: int,
    as_of: AsOfQuery = None,
    regime: Annotated[
        list[str] | None,
        Query(description="Narrow the regimes to any of these codes."),
    ] = None,
) -> PersonExposure:
    """A restricted person's exposure is read only by callers who may decide about
    them."""
    person = await logic.get_person(conn, person_id)
    removal.require_visible(authz, person)
    return await exposure.person_exposure(
        conn, person, as_of or exposure.today(), regime
    )


@router.post(
    "/{person_id}/_restrict",
    summary="Restrict a person while a dispute is open",
    description=(
        "The person's data is kept and shown only to callers who may decide about "
        "them; the status sweep leaves them alone until the restriction is "
        "lifted. Admin only."
    ),
    dependencies=[PERSON_REMOVE, NOTE],
)
async def restrict_person(
    conn: ConnDep, op: OperationDep, person_id: int
) -> PersonDetail:
    person = await removal.restrict_person(conn, person_id, op)
    await commit(conn, op)
    return await logic.read_person(conn, person)


@router.post(
    "/{person_id}/_suppress",
    summary="Suppress a person after a successful objection or erasure",
    description=(
        "Deletes the person's facts and label at once, keeps their life dates, "
        "their records and their tenures, and refuses any later write to the "
        "person. Admin only."
    ),
    dependencies=[PERSON_REMOVE, NOTE],
)
async def suppress_person(
    conn: ConnDep, op: OperationDep, person_id: int
) -> PersonDetail:
    person = await removal.suppress_person(conn, person_id, op)
    await commit(conn, op)
    return await logic.read_person(conn, person)


@router.post(
    "/{person_id}/_release",
    summary="Lift a person's restriction or suppression",
    description=(
        "The person takes the status their tenures and life dates give today: "
        "active, pending or removed. Admin only."
    ),
    dependencies=[PERSON_REMOVE, NOTE],
)
async def release_person(
    conn: ConnDep, op: OperationDep, person_id: int
) -> PersonDetail:
    person = await removal.release_person(conn, person_id, exposure.today(), op)
    await commit(conn, op)
    return await logic.read_person(conn, person)


@router.post(
    "/{person_id}/_split",
    summary="Split records off a person",
    description=SPLIT_DESCRIPTION,
    status_code=status.HTTP_201_CREATED,
    responses={status.HTTP_200_OK: {"model": PersonDetail}},
    dependencies=[PERSON_WRITE],
)
async def split_person(
    conn: ConnDep,
    op: OperationDep,
    person_id: int,
    data: PersonSplit,
    request: Request,
    response: Response,
) -> PersonDetail:
    person = await logic.split_person(conn, person_id, data, op)
    await commit(conn, op)
    if data.into is not None:
        response.status_code = status.HTTP_200_OK
    response.headers["Location"] = request.app.url_path_for(
        "get_person", person_id=person.id
    )
    return await logic.read_person(conn, person)


@router.get("/{person_id}", summary="Get a person by id", dependencies=[PERSON_READ])
async def get_person(conn: ConnDep, authz: AuthzDep, person_id: int) -> PersonDetail:
    person = await logic.get_person(conn, person_id)
    return await answer(conn, authz, person)


@router.get(
    "/r/{namespace}/{key}",
    summary="Get a person by record key",
    dependencies=[PERSON_READ],
)
async def get_person_by_key(
    conn: ConnDep, authz: AuthzDep, namespace: str, key: str
) -> PersonDetail:
    person = await logic.get_person_by_key(conn, namespace, key)
    return await answer(conn, authz, person)


@router.patch(
    "/r/{namespace}/{key}",
    summary="Create or update a person by record key",
    responses={status.HTTP_201_CREATED: {"model": PersonDetail}},
    dependencies=[PERSON_WRITE],
)
async def write_person(
    conn: ConnDep,
    namespace: str,
    key: str,
    data: PersonWrite,
    response: Response,
    op: OperationDep,
) -> PersonDetail:
    person, created = await logic.write_person(conn, namespace, key, data, op)
    await commit(conn, op)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return await answer(conn, op.authz, person)


@router.post(
    "",
    summary="Create a person without a record key",
    description=CREATE_DESCRIPTION,
    status_code=status.HTTP_201_CREATED,
    dependencies=[PERSON_WRITE, requires_user()],
)
async def create_person(
    conn: ConnDep, data: PersonWrite, op: OperationDep
) -> PersonDetail:
    person, _ = await logic.write_person(conn, None, None, data, op)
    await commit(conn, op)
    return await answer(conn, op.authz, person)


@router.delete(
    "/{person_id}",
    summary="Delete a person by id",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[PERSON_WRITE, NOTE],
)
async def delete_person(conn: ConnDep, op: OperationDep, person_id: int) -> None:
    await logic.delete_person(conn, person_id, op)
    await commit(conn, op)


@router.delete(
    "/r/{namespace}/{key}",
    summary="Delete a person by record key",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[PERSON_WRITE, NOTE],
)
async def delete_person_by_key(
    conn: ConnDep, op: OperationDep, namespace: str, key: str
) -> None:
    person = await logic.get_person_by_key(conn, namespace, key)
    await logic.delete_person(conn, person.id, op)
    await commit(conn, op)


add_fact_routes(router, person_table)
add_history_route(router, person_table)
add_distinct_routes(router, person_table)
