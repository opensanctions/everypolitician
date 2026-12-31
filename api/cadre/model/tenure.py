from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    Table,
    Text,
    func,
)

from cadre.model.base import (
    changed_at_column,
    merged_into_column,
    merged_into_index,
    metadata,
    timestamp_columns,
)


class TenureStatus(StrEnum):
    current = "current"
    ended = "ended"
    unknown = "unknown"


tenure_table = Table(
    "tenure",
    metadata,
    Column("id", Integer, primary_key=True),
    # The ends are records, not ids, so a merge that moves the records carries the
    # tenure along without touching it. No foreign key can see them; deletes of a
    # person or position check them in `delete_resource`. Picked from what the
    # tenure's records say, see `tenure_record_table`.
    Column("person_namespace", Text, nullable=False),
    Column("person_key", Text, nullable=False),
    Column("position_namespace", Text, nullable=False),
    Column("position_key", Text, nullable=False),
    # Partial ISO dates: 2019, 2019-05, 2019-05-03.
    Column("start_date", Text),
    Column("end_date", Text),
    Column("term_start", Text),
    Column("term_end", Text),
    Column("declaration_date", Text),
    # The date the tenure counts as over from, for its windows; null while it may
    # still be held. Picked, see `pick_tenure_columns`.
    Column("ended_on", Text),
    Column("status", Text, nullable=False),
    merged_into_column("tenure"),
    merged_into_index("tenure"),
    *timestamp_columns(),
    changed_at_column(),
    Index("ix_tenure_person", "person_namespace", "person_key"),
    Index("ix_tenure_position", "position_namespace", "position_key"),
)


# What each record of a tenure says its ends are. A fold puts the records of several
# sources on one tenure, which has room for one pair of ends; when a person or a
# position is split, this tells which of those records belong to which side.
tenure_record_table = Table(
    "tenure_record",
    metadata,
    # Always `tenure`: the record's key needs it.
    Column("resource", Text, primary_key=True, server_default="tenure"),
    Column("namespace", Text, primary_key=True),
    Column("key", Text, primary_key=True),
    Column("person_namespace", Text, nullable=False),
    Column("person_key", Text, nullable=False),
    Column("position_namespace", Text, nullable=False),
    Column("position_key", Text, nullable=False),
    # The clock and not the transaction's time, since the latest write is the one the
    # tenure takes its ends from.
    Column(
        "written_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.clock_timestamp(),
    ),
    ForeignKeyConstraint(
        ["resource", "namespace", "key"],
        ["record.resource", "record.namespace", "record.key"],
        ondelete="CASCADE",
    ),
    Index("ix_tenure_record_person", "person_namespace", "person_key"),
    Index("ix_tenure_record_position", "position_namespace", "position_key"),
)


@dataclass(frozen=True)
class TenureDates:
    """The dates a tenure is read by, as partial ISO dates.

    What the rules compare and derive from, apart from the row they came from, so
    the dates picked for a write are read the same way as those stored.
    """

    start_date: str | None = None
    end_date: str | None = None
    term_start: str | None = None
    term_end: str | None = None
    # A day the office was held, which dates neither end.
    declaration_date: str | None = None

    @property
    def starts(self) -> tuple[str | None, str | None]:
        """The dates of the start: the tenure's own, then its term's."""
        return (self.start_date, self.term_start)

    @property
    def ends(self) -> tuple[str | None, str | None]:
        """The dates of the end: the tenure's own, then its term's."""
        return (self.end_date, self.term_end)


class Tenure(BaseModel):
    """One row of the tenure table: a person holding a position for one term."""

    id: int
    person_namespace: str
    person_key: str
    position_namespace: str
    position_key: str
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

    @property
    def dates(self) -> TenureDates:
        return TenureDates(
            start_date=self.start_date,
            end_date=self.end_date,
            term_start=self.term_start,
            term_end=self.term_end,
            declaration_date=self.declaration_date,
        )
