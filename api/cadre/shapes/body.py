"""Wire shapes of the body resource."""

from collections.abc import Sequence

from pydantic import Field

from cadre.model import Body, Record, Status
from cadre.shapes.common import (
    RecordRead,
    RecordRef,
    ResourceWrite,
    SplitWrite,
    WriteModel,
)
from cadre.shapes.fact import FactsRead


class BodyFields(WriteModel):
    """What a write sets on a body, whether it creates, updates or splits."""

    REQUIRED = frozenset({"territory"})

    label: str | None = Field(
        default=None,
        examples=["Deutsche Bundesbank"],
        description=(
            "Picked from the name, then the alias facts when a write leaves it "
            "empty; a create with neither is refused."
        ),
    )
    body_type_code: str | None = Field(
        default=None,
        examples=["central_bank"],
        description="Null until the body is aligned to a type.",
    )
    territory: RecordRef | None = Field(
        default=None,
        description=(
            "The jurisdiction, for state and non-state bodies alike: a party's or a "
            "church's subnational organisation is a body of its own in its territory. "
            "A diplomatic mission's is the sending state."
        ),
    )
    receiving_territory: RecordRef | None = Field(
        default=None,
        description=(
            "The state or organisation a diplomatic mission is accredited to, not "
            "where it sits: an embassy to the Holy See in Rome has the Holy See. The "
            "main one when there are several; null for every other body."
        ),
    )
    parent: RecordRef | None = Field(
        default=None,
        description=(
            "The body this one is part of: a committee's legislature, a party's "
            "national organisation."
        ),
    )
    status: Status | None = Field(
        default=Status.active,
        description=(
            "A body whose `dissolutionDate` fact has passed is dissolved, unless it "
            "is historical; the status is as written when it has no such fact."
        ),
    )
    expected_size: int | None = Field(default=None, ge=0)


class BodyWrite(BodyFields, ResourceWrite):
    """A body: an organisation positions sit in, state or not, with a jurisdiction."""


class BodySplit(BodyFields, SplitWrite):
    """The records that leave a body, and what the new one is."""


class BodyRead(Body):
    records: list[RecordRead]

    @classmethod
    def of(cls, body: Body, records: Sequence[Record]) -> "BodyRead":
        """Build the read shape from a row and its records."""
        return cls(
            **body.model_dump(),
            records=[RecordRead.model_validate(r) for r in records],
        )


class BodyDetail(BodyRead):
    """A body with its live facts, as single reads and writes answer."""

    facts: FactsRead


class BodyHit(BodyRead):
    """A body as a reconcile query answers it, with its rank."""

    score: float
