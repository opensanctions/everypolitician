from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Index,
    Integer,
    Table,
    Text,
    func,
)

from cadre.model.base import metadata

# Pairs of resources a split decided are not one, which no merge or fold rejoins. The
# ids stand for the `ep` records with those keys, so a pair follows the merges that
# move either side.
distinction_table = Table(
    "distinction",
    metadata,
    Column("resource", Text, primary_key=True),
    Column("low_id", Integer, primary_key=True),
    Column("high_id", Integer, primary_key=True),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    CheckConstraint("low_id < high_id", name="ordered"),
    Index("ix_distinction_high_id", "resource", "high_id"),
)
