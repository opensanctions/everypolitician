"""Distinction routes: listing what is marked as not one, marking and lifting."""

from typing import Annotated

from fastapi import APIRouter, Path, status
from sqlalchemy import Table

from cadre.api.params import NOTE, OperationDep
from cadre.auth import requires, requires_user
from cadre.authz import Action, Resource
from cadre.db import ConnDep
from cadre.logic.distinct import (
    distinct_from,
    lift_distinction,
    lock_rows,
    set_distinct,
)
from cadre.logic.operation import commit
from cadre.logic.record import get_resource
from cadre.shapes.common import DistinctRead


def add_distinct_routes(router: APIRouter, table: Table) -> None:
    """Add the distinctions of one resource to a record-addressed resource's router."""
    resource = table.name
    write = requires(Resource(resource), Action.write)

    @router.get(
        f"/{{{resource}_id}}/_distinct",
        summary=f"List what a {resource} is marked distinct from",
        description=(
            "The live resources marked as not this one. No merge, `same_as` or fold "
            "joins them, and a reconcile query with `like` leaves them out."
        ),
        dependencies=[requires(Resource(resource), Action.read)],
    )
    async def list_distinct(
        conn: ConnDep, resource_id: Annotated[int, Path(alias=f"{resource}_id")]
    ) -> list[DistinctRead]:
        await get_resource(conn, table, resource_id)
        ids = await distinct_from(conn, resource, resource_id)
        return [DistinctRead(id=other) for other in ids]

    @router.put(
        f"/{{{resource}_id}}/_distinct/{{other_id}}",
        summary=f"Mark two {router.prefix.strip('/')} distinct",
        description=(
            "For two that look like one and are not: no merge, `same_as` or fold joins "
            "them until a user lifts the mark. A split marks its two sides itself. "
            "Mark only what is known to be distinct, not what found no match. Marking "
            "a pair again changes nothing."
        ),
        status_code=status.HTTP_204_NO_CONTENT,
        dependencies=[write, NOTE],
    )
    async def mark(
        conn: ConnDep,
        op: OperationDep,
        resource_id: Annotated[int, Path(alias=f"{resource}_id")],
        other_id: int,
    ) -> None:
        await lock_rows(conn, table, [resource_id, other_id])
        for held in (resource_id, other_id):
            await get_resource(conn, table, held)
        await set_distinct(conn, table, resource_id, other_id, op)
        await commit(conn, op)

    @router.delete(
        f"/{{{resource}_id}}/_distinct/{{other_id}}",
        summary=f"Lift the mark that keeps two {router.prefix.strip('/')} distinct",
        description=(
            "Lets the two be merged again. Only user accounts may call it, so that no "
            "job overrules the decision. 404 when they are not marked."
        ),
        status_code=status.HTTP_204_NO_CONTENT,
        dependencies=[write, requires_user("Lifting a distinction"), NOTE],
    )
    async def lift(
        conn: ConnDep,
        op: OperationDep,
        resource_id: Annotated[int, Path(alias=f"{resource}_id")],
        other_id: int,
    ) -> None:
        for held in (resource_id, other_id):
            await get_resource(conn, table, held)
        await lift_distinction(conn, table, resource_id, other_id, op)
        await commit(conn, op)
