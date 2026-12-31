"""Shapes shared by every resource: record references, pages and the error body."""

from datetime import datetime
from enum import StrEnum
from typing import Any, ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from cadre.exc import InvalidWrite
from cadre.shapes.audit import AuditWrite
from cadre.shapes.fact import FactsWrite


class RecordRef(BaseModel):
    """A reference to a resource by one of its records: a namespace and a key.

    Every reference in a request body is a record, never an id, so a job addresses
    what it knows by the keys it holds.
    """

    # Hashable, so that a reference keys a mapping.
    model_config = ConfigDict(frozen=True)

    namespace: str = Field(examples=["wikidata"])
    key: str = Field(examples=["Q985"])


class RecordRead(RecordRef):
    model_config = ConfigDict(frozen=True, from_attributes=True)

    created_at: datetime
    updated_at: datetime


class WriteModel(BaseModel):
    """The body of a write, which only changes the fields it gives (JSON Merge Patch).

    A field left out keeps its stored value; a field sent as null goes back to what a
    create would give it. A create needs every field in `REQUIRED`, and no write may
    null one.
    """

    REQUIRED: ClassVar[frozenset[str]] = frozenset()
    # Fields the logic applies itself rather than storing as a column.
    APPLIED: ClassVar[frozenset[str]] = frozenset({"same_as"})

    audit: AuditWrite | None = None

    def given(self, creating: bool) -> dict[str, Any]:
        """Return the fields this write sets, by name, with enums as their values."""
        fields = type(self).model_fields
        names = fields.keys() if creating else self.model_fields_set
        values: dict[str, Any] = {}
        for name in names:
            # The audit block is the write's operation's, never a column.
            if name in self.APPLIED or name == "audit":
                continue
            value = getattr(self, name)
            if value is None:
                if name in self.REQUIRED:
                    msg = f"Field {name!r} is required"
                    raise InvalidWrite(msg, loc=("body", name))
                value = fields[name].get_default(call_default_factory=True)
            if isinstance(value, StrEnum):
                value = value.value
            elif isinstance(value, list):
                value = [v.value if isinstance(v, StrEnum) else v for v in value]
            values[name] = value
        return values


class ResourceWrite(WriteModel):
    """The body of a write to a record-addressed resource."""

    APPLIED = frozenset({"same_as", "facts"})

    same_as: list[RecordRef] = Field(
        default_factory=list,
        description=(
            "Further records to attach to the resource this write addresses. Records "
            "held by several resources merge them first; a merge a rule refuses "
            "rejects the write whole."
        ),
    )
    facts: FactsWrite | None = Field(
        default=None,
        description=(
            "Facts to add to the record this write addresses, never to `same_as`; "
            "the calling account is their author. The block only adds: retiring a "
            "fact is a separate call on the fact routes."
        ),
    )


class MergeWrite(BaseModel):
    """The body of a merge: records of the resources to fold into one.

    The resource with the lowest id survives. The others' records move to it, so their
    facts and the tenure ends that name them follow, and each loser becomes a
    tombstone that redirects to the survivor.
    """

    records: list[RecordRef] = Field(min_length=2)
    audit: AuditWrite | None = None


class SplitWrite(WriteModel):
    """The body of a split: the records that move, and what they move to.

    What it doesn't name stays, the resource's own `ep` record always. The other
    fields are those of the new resource, with what a create of it needs; with
    `into` there is none.
    """

    APPLIED = frozenset({"records", "into"})

    records: list[RecordRef] = Field(
        min_length=1,
        description=(
            "The records to move, with their facts. The `ep` record of a resource "
            "merged into this one makes its id redirect to where the records go."
        ),
    )
    into: int | None = Field(
        default=None,
        description=(
            "The id of an existing resource the records belong to, instead of a new "
            "one. It must be marked distinct from this one, as after a split that "
            "left a record behind. No field of a new resource goes with it."
        ),
    )

    @model_validator(mode="after")
    def no_fields_with_into(self) -> Self:
        fields = sorted(self.model_fields_set - {"records", "into", "audit"})
        if self.into is not None and fields:
            raise ValueError(f"A split into a resource takes no {', '.join(fields)}")
        return self


class DistinctRead(BaseModel):
    """A resource marked as not the one it is listed for."""

    id: int


class ListSort(StrEnum):
    """The order a list of resources is read in."""

    changed = "changed"
    created = "created"
    label = "label"


class SortOrder(StrEnum):
    """The direction a list is read in its sort."""

    asc = "asc"
    desc = "desc"


class Page[T](BaseModel):
    """One page of a listing."""

    results: list[T]
    total: int
    limit: int
    offset: int


class ErrorItem(BaseModel):
    """One field-level issue, in the `loc`/`msg`/`type` convention FastAPI uses."""

    loc: list[str | int]
    msg: str
    type: str


class ErrorResponse(BaseModel):
    """The body of every non-2xx response."""

    detail: str
    errors: list[ErrorItem] = []


# OpenAPI `responses` entry shared by every route.
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {
        "model": ErrorResponse,
        "description": "Malformed or integrity-violating request",
    },
    401: {"model": ErrorResponse, "description": "Missing or invalid bearer token"},
    403: {"model": ErrorResponse, "description": "The account lacks the permission"},
    404: {"model": ErrorResponse, "description": "No such resource or record"},
    409: {"model": ErrorResponse, "description": "Record attached to another resource"},
}
