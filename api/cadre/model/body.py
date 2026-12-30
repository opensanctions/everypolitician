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

body_table = Table(
    "body",
    metadata,
    Column("id", Integer, primary_key=True),
    # Null until the body is aligned to a type.
    Column("body_type_code", Text, ForeignKey("body_type.code"), index=True),
    # The jurisdiction, for state and non-state bodies alike.
    Column(
        "territory_id", Integer, ForeignKey("territory.id"), nullable=False, index=True
    ),
    # The state or organisation a diplomatic mission is accredited to; its territory
    # is the sending state.
    Column("receiving_territory_id", Integer, ForeignKey("territory.id"), index=True),
    Column("parent_id", Integer, ForeignKey("body.id"), index=True),
    Column("label", Text, nullable=False),
    Column("status", Text, nullable=False),
    # A partial ISO date. Picked, see `pick_dissolution`.
    Column("dissolution_date", Text),
    Column("expected_size", Integer),
    merged_into_column("body"),
    merged_into_index("body"),
    *timestamp_columns(),
    changed_at_column(),
)


class Body(BaseModel):
    """One row of the body table."""

    id: int
    body_type_code: str | None
    territory_id: int
    receiving_territory_id: int | None
    parent_id: int | None
    label: str
    status: Status
    dissolution_date: str | None
    expected_size: int | None
    created_at: datetime
    updated_at: datetime
    changed_at: datetime
