"""Wire shapes of the position resource."""

from collections.abc import Sequence

from pydantic import Field

from cadre.model import Position, Record, Status
from cadre.shapes.common import (
    RecordRead,
    RecordRef,
    ResourceWrite,
    SplitWrite,
    WriteModel,
)
from cadre.shapes.fact import FactsRead


class PositionFields(WriteModel):
    """What a write sets on a position, whether it creates, updates or splits."""

    label: str | None = Field(
        default=None,
        examples=["Minister of Finance"],
        description=(
            "Picked from the name, then the alias facts when a write leaves it "
            "empty; a create with neither is refused."
        ),
    )
    position_type_code: str | None = Field(
        default=None,
        examples=["government.minister"],
        description=(
            "Null until the position is aligned to a type; `aligned=false` lists the "
            "queue."
        ),
    )
    territory: RecordRef | None = Field(
        default=None,
        description=(
            "The territory that entrusts the function, independent of the body's: "
            "most positions have no body. A diplomat's is the sending state. A write "
            "that leaves it empty takes the body's territory; a create with neither "
            "is refused. The `country` and `subnationalArea` facts are derived from "
            "it and cannot be written."
        ),
    )
    receiving_territory: RecordRef | None = Field(
        default=None,
        description=(
            "The state or organisation a diplomat is accredited to; null for every "
            "other position. Accreditations to two states are two positions. Never "
            "taken from the body, whose own can differ."
        ),
    )
    body: RecordRef | None = Field(
        default=None, description="The body the position sits in, if any."
    )
    status: Status | None = Field(
        default=Status.active,
        description=(
            "A position whose territory, or any territory above it, is historical "
            "is historical whatever is written. Otherwise a position whose "
            "`dissolutionDate` fact has passed is dissolved, and the status is as "
            "written when it has none."
        ),
    )
    expected_size: int | None = Field(default=None, ge=0)


class PositionWrite(PositionFields, ResourceWrite):
    """A position: an office, in a territory and maybe in a body.

    Exposure follows from the type the position is aligned to, never from a flag.
    """


class PositionSplit(PositionFields, SplitWrite):
    """The records that leave a position, and what the new one is."""


class PositionRead(Position):
    records: list[RecordRead]

    @classmethod
    def of(cls, position: Position, records: Sequence[Record]) -> "PositionRead":
        """Build the read shape from a row and its records."""
        return cls(
            **position.model_dump(),
            records=[RecordRead.model_validate(r) for r in records],
        )


class PositionDetail(PositionRead):
    """A position with its live facts, as single reads and writes answer."""

    facts: FactsRead


class SuccessorWrite(WriteModel):
    """A link from the position the write addresses to the one that replaced it.

    A temporal statement: position A replaced position B at a point in time. It is a
    table rather than a column so that splits and joins can be modelled, which is why
    the two are distinct positions and never merged.
    """

    APPLIED = frozenset({"successor"})

    successor: RecordRef = Field(
        description="The pair addresses the link, so every write names the successor."
    )
    source_url: str | None = None
    note: str | None = None


class PositionHit(PositionRead):
    """A position as a reconcile query answers it, with its rank."""

    score: float
