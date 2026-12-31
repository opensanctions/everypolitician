"""Wire shapes of the audit log: the note a write carries, and the events it reads."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AuditWrite(BaseModel):
    """What a write tells the audit log about itself."""

    note: str | None = Field(
        default=None,
        description=(
            "Why the write was made, such as why two resources were merged or how its "
            "values were inferred. Stored on the write's audit event, not interpreted."
        ),
    )


class MovedRecord(BaseModel):
    """A record a merge or a split moved from one resource to another."""

    resource: str | None = Field(
        default=None,
        description=(
            "The type of both, since splitting a person or a position can also move "
            "records between tenures. Null where the event does not say."
        ),
    )
    namespace: str
    key: str
    from_id: int
    to_id: int


class RepointedRows(BaseModel):
    """The rows a merge pointed at the survivor in one column that named the loser.

    Records tell what the loser held, but not which rows named it by id, so a caller
    who splits the survivor later finds here what to move along.
    """

    table: str
    column: str
    from_id: int
    to_id: int
    rows: list[dict[str, Any]] = Field(
        description="The primary keys of the rows, as they stand after the merge."
    )
    dropped: list[dict[str, Any]] = Field(
        description="The rows deleted whole, since the survivor had the same ones."
    )


class TouchedResource(BaseModel):
    """A resource an event touched: its id as text, or its code."""

    resource: str
    ref: str


class EventRead(BaseModel):
    """One write call: who made it, on which route, with what, and what it touched."""

    id: int
    account_id: int
    action: str = Field(
        description="The route: its method and its path within the API version.",
        examples=["PATCH /persons/r/{namespace}/{key}"],
    )
    note: str | None
    body: Any = Field(description="The request body as sent; null when it had none.")
    moved: list[MovedRecord]
    repointed: list[RepointedRows]
    resources: list[TouchedResource]
    created_at: datetime
