from datetime import date, datetime
from enum import StrEnum

import sqlalchemy as sa
from pydantic import BaseModel
from sqlalchemy import Column, Integer, Table, Text

from cadre.model.base import (
    changed_at_column,
    merged_into_column,
    merged_into_index,
    metadata,
    timestamp_columns,
)


class PersonStatus(StrEnum):
    """What cadre may hold about a person.

    Active, pending and removed follow the person's tenures, life dates and the
    clock. Restriction and suppression are decisions and outrank them.
    """

    # Alive and in scope: everything is held.
    active = "active"
    # Everything is held until a known day: dead, or out of scope.
    pending = "pending"
    # Only the row, its records, tenures and life dates are held.
    removed = "removed"
    # Kept but not used while a dispute is open; decided by a human.
    restricted = "restricted"
    # Not processed after a successful objection or erasure; decided by a human.
    suppressed = "suppressed"


# The states a human decides, which the sweep never overwrites.
DECIDED = frozenset({PersonStatus.restricted, PersonStatus.suppressed})
# The states whose picking keeps a slimmed person's life-date years.
REMOVED = frozenset({PersonStatus.removed, PersonStatus.suppressed})

person_table = Table(
    "person",
    metadata,
    Column("id", Integer, primary_key=True),
    # Null once a removed person is slimmed.
    Column("label", Text),
    # Partial ISO dates picked from the birthDate and deathDate facts: the earliest
    # of the most precise values, so of two death dates the one that ends a tenure
    # sooner wins.
    Column("birth_date", Text),
    Column("death_date", Text),
    Column("status", Text, nullable=False, server_default=PersonStatus.pending.value),
    # The day the person was first found with no tenure that puts them in scope;
    # null while one does. A person starts out of scope, since tenures come later.
    Column("out_of_scope_since", sa.Date, server_default=sa.func.current_date()),
    merged_into_column("person"),
    merged_into_index("person"),
    *timestamp_columns(),
    changed_at_column(),
)


class Person(BaseModel):
    """One row of the person table."""

    id: int
    label: str | None
    birth_date: str | None
    death_date: str | None
    status: PersonStatus
    out_of_scope_since: date | None
    created_at: datetime
    updated_at: datetime
    changed_at: datetime
