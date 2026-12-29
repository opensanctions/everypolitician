"""Fact routes: one record's fact set on every resource, and retiring facts by id."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from followthemoney.types import registry
from sqlalchemy import Table

from cadre.api.params import NOTE, OperationDep
from cadre.auth import AuthzDep, require_account, requires
from cadre.authz import Action, Resource
from cadre.db import ConnDep
from cadre.logic import fact as logic
from cadre.logic import removal, retire
from cadre.logic.operation import commit
from cadre.logic.person import get_person
from cadre.model import person_table
from cadre.shapes.fact import FactIds, FactProperty, Language, RecordFactRead

router = APIRouter(prefix="/facts", tags=["Facts"])

FactResource = Literal["territory", "body", "position", "person", "tenure"]


@router.get(
    "/_languages",
    summary="List the languages a fact may be in",
    dependencies=[Depends(require_account)],
)
async def list_languages() -> list[Language]:
    """List every language a fact's `lang` may name, by label, to any account; a
    fixed list, so it is not paged."""
    languages = [Language(code=c, label=n) for c, n in registry.language.names.items()]
    return sorted(languages, key=lambda language: language.label)


@router.get(
    "/_properties",
    summary="List the properties a resource's facts may use",
    dependencies=[Depends(require_account)],
)
async def list_properties(
    resource: Annotated[FactResource, Query(description="The kind of resource")],
    derived: Annotated[
        bool,
        Query(description="Include the properties cadre derives, to show facts by"),
    ] = False,
) -> list[FactProperty]:
    """List the properties a write may give facts of on the resource, by name, to any
    account: its FollowTheMoney schema's, less relations, the properties cadre refuses
    and, unless `derived` is set, those it derives. A fixed list, so it is not
    paged."""
    return [
        FactProperty(name=p.name, label=p.label, type=p.type.name, format=p.format)
        for p in logic.list_properties(resource, derived)
    ]


def add_fact_routes(router: APIRouter, table: Table) -> None:
    """Add the routes on one record's facts to a record-addressed resource's router."""
    noun = table.name
    resource = Resource(table.name)

    @router.get(
        "/r/{namespace}/{key}/facts",
        summary=f"List the facts of a {noun} record",
        dependencies=[requires(resource, Action.read)],
    )
    async def list_record_facts(
        conn: ConnDep,
        authz: AuthzDep,
        namespace: str,
        key: str,
        include_deleted: Annotated[
            bool, Query(description="Include retired facts")
        ] = False,
    ) -> dict[str, list[RecordFactRead]]:
        """The facts of one record by property, retired ones with their `deleted_at`
        when `include_deleted` is set. A resource's own read shows the live facts of
        all its records at once."""
        if table is person_table:
            person_id = await logic.require_record(conn, table, namespace, key)
            removal.require_visible(authz, await get_person(conn, person_id))
        return await logic.list_record_facts(
            conn, table, namespace, key, include_deleted
        )

    @router.delete(
        "/r/{namespace}/{key}/facts",
        summary=f"Retire the facts of a {noun} record",
        status_code=status.HTTP_204_NO_CONTENT,
        dependencies=[requires(resource, Action.write), NOTE],
    )
    async def retire_record_facts(
        conn: ConnDep, op: OperationDep, namespace: str, key: str
    ) -> None:
        """Retire every live fact of the record, whoever wrote it."""
        await retire.retire_record_facts(conn, table, namespace, key, op)
        await commit(conn, op)


# Which resource a fact id belongs to is only known after a lookup, so these routes
# check the permission in logic; an anonymous caller is refused before that lookup.
@router.delete(
    "/{fact_id}",
    summary="Retire a fact",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[NOTE],
)
async def retire_fact(conn: ConnDep, op: OperationDep, fact_id: int) -> None:
    """Retire one fact, a no-op when it is already retired; 404 on an unknown id.
    Needs `write` on the fact's resource, whoever wrote the fact."""
    await retire.retire_facts(conn, op, [fact_id], batch=False)
    await commit(conn, op)


@router.post(
    "/_delete",
    summary="Retire several facts",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def retire_facts(conn: ConnDep, op: OperationDep, data: FactIds) -> None:
    """Retire several facts, all or nothing: an unknown id is 404 on it and a denied
    resource 403, and either retires none. The call of a job's fact diff."""
    await retire.retire_facts(conn, op, data.ids)
    await commit(conn, op)
