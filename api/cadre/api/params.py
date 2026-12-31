"""Query parameters, route descriptions and the write dependency shared by routers."""

from datetime import date
from typing import Annotated, Any

from fastapi import Depends, Query, Request

from cadre.auth import AccountDep, AuthzDep
from cadre.logic.operation import Operation
from cadre.shapes.common import ListSort, SortOrder

LimitQuery = Annotated[int, Query(ge=1, le=1000)]
OffsetQuery = Annotated[int, Query(ge=0)]
SearchQuery = Annotated[
    str | None,
    Query(
        description=(
            "Every word prefixes a word of what reconcile searches: names in every "
            "language, record keys and the labels of neighbours. It filters and "
            "does not rank."
        )
    ),
]
SortQuery = Annotated[
    ListSort | None,
    Query(
        description=(
            "Ties fall back to label, A to Z, then id, since a job's bulk writes "
            "share one timestamp. In id order when absent."
        )
    ),
]
OrderQuery = Annotated[
    SortOrder,
    Query(description="The direction of the sort's own key; its ties never turn."),
]
AsOfQuery = Annotated[
    date | None, Query(description="The day the answer is for; today when absent.")
]
NoteQuery = Annotated[
    str | None,
    Query(
        description=(
            "Why the write was made, for its audit event: the `audit.note` of a call "
            "that has no body."
        )
    ),
]

CREATE_DESCRIPTION = (
    "Creates a resource whose only record is its `ep` record, from the body a create "
    "by record key takes; `same_as` is refused. Only user accounts may call it: a job "
    "creates by record key, so that its re-runs update what it wrote."
)

MERGE_DESCRIPTION = (
    "Folds the resources holding the given records into the one with the lowest id "
    "and answers its detail read; records all on one resource are a no-op. Records, "
    "facts and the tenure ends that name them follow; the losers become tombstones "
    "that redirect a `GET` to the survivor. 409 when a rule keeps the resources "
    "distinct, 404 on a record nothing holds."
)


SPLIT_DESCRIPTION = (
    "Moves the given records, with their facts, to a new resource and answers its "
    "detail read. The two are marked distinct, so that no merge or `same_as` rejoins "
    "them, and both keep the marks the resource had; only a user can lift one.\n\n"
    "Name every record of the other resource in one call, as what is split off "
    "separately is marked distinct too. That includes the `ep` record of a resource "
    "merged in by mistake: else its old id, and the tenures that use it, stay.\n\n"
    "Tenures follow the record they name, and one with records of both sides is "
    "divided in two. What names the resource by id stays, and is moved by writing "
    "it: a position's pages and successors; a body's positions, child bodies and "
    "terms; a territory's positions, bodies and children.\n\n"
    "404 on a record nothing holds, 409 on one that another resource holds."
)


def note_param(note: NoteQuery = None) -> None:
    """Declare the `note` query parameter; `get_operation` reads it."""


# The note of a write without a body, for its `dependencies`.
NOTE = Depends(note_param)


async def get_operation(
    request: Request, account: AccountDep, authz: AuthzDep
) -> Operation:
    """Build the operation of a write call: its caller, its route, and what it sent.

    The note comes from the body's `audit` block or, for a call without a body, the
    `note` query parameter. The body is kept as sent; the route's shape has already
    validated it.
    """
    body: Any = await request.json() if await request.body() else None
    note = request.query_params.get("note") if body is None else None
    if isinstance(body, dict) and isinstance(body.get("audit"), dict):
        note = body["audit"].get("note")
    action = f"{request.method} {request.scope['route'].path}"
    return Operation(account, authz, action, body=body, note=note)


OperationDep = Annotated[Operation, Depends(get_operation)]
