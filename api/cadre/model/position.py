from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import Column, ForeignKey, Integer, Table, Text

from cadre.model.base import (
    changed_at_column,
    merged_into_column,
    merged_into_index,
    metadata,
    timestamp_columns,
)
from cadre.model.territory import Status

position_table = Table(
    "position",
    metadata,
    Column("id", Integer, primary_key=True),
    # Null until the position is aligned to a type.
    Column("position_type_code", Text, ForeignKey("position_type.code"), index=True),
    # The territory that entrusts the function, a diplomat's sending state.
    Column(
        "territory_id", Integer, ForeignKey("territory.id"), nullable=False, index=True
    ),
    # The state or organisation a diplomat is accredited to. Independent of the
    # body's: one embassy can hold the ambassadors to several states.
    Column("receiving_territory_id", Integer, ForeignKey("territory.id"), index=True),
    Column("body_id", Integer, ForeignKey("body.id"), index=True),
    Column("label", Text, nullable=False),
    Column("status", Text, nullable=False),
    # A partial ISO date. Picked, see `pick_dissolution`.
    Column("dissolution_date", Text),
    Column("expected_size", Integer),
    merged_into_column("position"),
    merged_into_index("position"),
    *timestamp_columns(),
    changed_at_column(),
)


class Position(BaseModel):
    """One row of the position table."""

    id: int
    position_type_code: str | None
    territory_id: int
    receiving_territory_id: int | None
    body_id: int | None
    label: str
    status: Status
    dissolution_date: str | None
    expected_size: int | None
    created_at: datetime
    updated_at: datetime
    changed_at: datetime


# A temporal statement, one position replaced by another, as a table rather than a
# column so splits and joins can be modelled. As a consequence the two are distinct
# positions, and a merge between them is refused.
position_successor_table = Table(
    "position_successor",
    metadata,
    Column("predecessor_id", Integer, ForeignKey("position.id"), primary_key=True),
    Column(
        "successor_id",
        Integer,
        ForeignKey("position.id"),
        primary_key=True,
        index=True,
    ),
    Column("source_url", Text),
    Column("note", Text),
    *timestamp_columns(),
)


class PositionSuccessor(BaseModel):
    """One row of the position_successor table: a position replaced by another."""

    predecessor_id: int
    successor_id: int
    source_url: str | None
    note: str | None
    created_at: datetime
    updated_at: datetime
