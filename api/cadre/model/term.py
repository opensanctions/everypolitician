from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Table,
    Text,
    UniqueConstraint,
    func,
)

from cadre.model.base import metadata

term_table = Table(
    "term",
    metadata,
    Column("id", Integer, primary_key=True),
    Column(
        "body_id", Integer, ForeignKey("body.id", ondelete="CASCADE"), nullable=False
    ),
    Column("label", Text),
    Column("start_date", Text, nullable=False),
    Column("end_date", Text, nullable=False),
    Column("source_url", Text),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    # Index the calendar by body and let a merge collapse identical terms after
    # its check for conflicts at month and year precision.
    UniqueConstraint("body_id", "start_date"),
)


class Term(BaseModel):
    """One immutable period in a body's legislative calendar."""

    id: int
    body_id: int
    label: str | None
    start_date: str
    end_date: str
    source_url: str | None
    created_at: datetime
