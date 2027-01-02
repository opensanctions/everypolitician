"""Wire shapes of the tenure resource."""

from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from cadre.model import Record, Tenure, TenureStatus
from cadre.shapes.common import RecordRead, RecordRef, ResourceWrite, SplitWrite
from cadre.shapes.fact import FactsRead

ENDS_DESCRIPTION = (
    "Stored as written and resolved to a resource on every read, so a merge that "
    "moves the record carries the tenure along."
)


class TenureWrite(ResourceWrite):
    """A tenure's ends and status; its dates are written as Occupancy facts.

    An end without a known date is a `status` fact that says `ended`, with its source.

    A write with a key no tenure holds creates one and folds it into the one live
    tenure of the same person and position whose start and end both fit, if only to
    the year, or whose start or end is in the same month while the other is missing.
    A write to a known key never folds.
    """

    REQUIRED = frozenset({"person", "position"})

    person: RecordRef | None = Field(default=None, description=ENDS_DESCRIPTION)
    position: RecordRef | None = Field(default=None, description=ENDS_DESCRIPTION)
    status: TenureStatus | None = Field(
        default=TenureStatus.unknown,
        description=(
            "Derived from the dates where they tell; a status they don't contradict "
            "stays. A `status` fact that says `ended`, its only valid value, outranks "
            "this field."
        ),
    )


class TenureSplit(SplitWrite):
    """The records that leave a tenure, and the ends of the new one if they differ."""

    person: RecordRef | None = Field(
        default=None,
        description="Whom the moved records name when a split leaves it empty.",
    )
    position: RecordRef | None = Field(
        default=None,
        description="Which position the moved records name when a split leaves it empty.",
    )
    status: TenureStatus | None = Field(
        default=TenureStatus.unknown,
        description="Derived from the dates of the moved records where they tell.",
    )


class TenureSort(StrEnum):
    """The order a list of tenures is read in.

    Both ends are offered since a caller listing one end's tenures sorts by the other.
    """

    start = "start"
    end = "end"
    person = "person"
    position = "position"


class TenureRead(BaseModel):
    """A tenure as read, with its ends resolved and its dates picked.

    The ends come back as written beside the resources holding them now; the date
    columns are picked from the tenure's Occupancy facts and no write can set them.
    `ended_on` uses the end date, then the term end. If both are missing,
    the later of a matching legislative calendar end and the declaration
    date counts for exposure. An earlier death takes precedence.
    The value is null if the end is unknown or still to come.
    """

    id: int
    person: RecordRef
    person_id: int | None
    position: RecordRef
    position_id: int | None
    start_date: str | None
    end_date: str | None
    term_start: str | None
    term_end: str | None
    declaration_date: str | None
    ended_on: str | None
    status: TenureStatus
    created_at: datetime
    updated_at: datetime
    changed_at: datetime
    records: list[RecordRead]

    @classmethod
    def of(
        cls,
        tenure: Tenure,
        records: Sequence[Record],
        person_id: int | None,
        position_id: int | None,
    ) -> "TenureRead":
        """Build the read shape from a row, its records and its resolved ends."""
        row = tenure.model_dump()
        person = RecordRef(
            namespace=row.pop("person_namespace"), key=row.pop("person_key")
        )
        position = RecordRef(
            namespace=row.pop("position_namespace"), key=row.pop("position_key")
        )
        return cls(
            **row,
            person=person,
            person_id=person_id,
            position=position,
            position_id=position_id,
            records=[RecordRead.model_validate(r) for r in records],
        )


class TenureDetail(TenureRead):
    """A tenure with its live facts, as single reads and writes answer."""

    facts: FactsRead
