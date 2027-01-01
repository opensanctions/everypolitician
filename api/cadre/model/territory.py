from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy import Boolean, Column, ForeignKey, Integer, Table, Text

from cadre.model.base import (
    changed_at_column,
    merged_into_column,
    merged_into_index,
    metadata,
    timestamp_columns,
)


class Level(StrEnum):
    """Level of government, rigour's levels plus one below the municipality."""

    international = "international"
    supranational = "supranational"
    national = "national"
    regional = "regional"
    subregional = "subregional"
    municipal = "municipal"
    submunicipal = "submunicipal"


class Status(StrEnum):
    active = "active"
    # No longer exists, but its holders can still matter.
    dissolved = "dissolved"
    # Ceased before the temporal scope of the data; set by hand, not from dates.
    historical = "historical"


territory_table = Table(
    "territory",
    metadata,
    Column("id", Integer, primary_key=True),
    # rigour's code where the territory is one of rigour's; finer units have none.
    Column("code", Text, unique=True),
    Column("label", Text, nullable=False),
    Column("level", Text, nullable=False),
    Column("is_country", Boolean, nullable=False),
    Column("parent_id", Integer, ForeignKey("territory.id"), index=True),
    Column("status", Text, nullable=False),
    # A partial ISO date, only beside the status `dissolved`.
    Column("dissolution_date", Text),
    Column("population", Integer),
    merged_into_column("territory"),
    merged_into_index("territory"),
    *timestamp_columns(),
    changed_at_column(),
)


class Territory(BaseModel):
    """One row of the territory table."""

    id: int
    code: str | None
    label: str
    level: Level
    is_country: bool
    parent_id: int | None
    status: Status
    dissolution_date: str | None
    population: int | None
    created_at: datetime
    updated_at: datetime
    changed_at: datetime
