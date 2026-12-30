"""receiving territory

Revision ID: d7f2c8a45e16
Revises: 6e1f3a9c2b75
Create Date: 2026-12-27 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d7f2c8a45e16"
down_revision: str | Sequence[str] | None = "6e1f3a9c2b75"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMN = "receiving_territory_id"


def upgrade() -> None:
    for table in ("body", "position"):
        op.add_column(table, sa.Column(COLUMN, sa.Integer(), nullable=True))
        op.create_foreign_key(
            op.f(f"fk_{table}_{COLUMN}_territory"), table, "territory", [COLUMN], ["id"]
        )
        op.create_index(op.f(f"ix_{table}_{COLUMN}"), table, [COLUMN])
    # Nothing wrote a seat, so no value is carried over.
    op.drop_column("body", "seat_id")


def downgrade() -> None:
    op.add_column("body", sa.Column("seat_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_body_seat_id_territory"), "body", "territory", ["seat_id"], ["id"]
    )
    for table in ("body", "position"):
        op.drop_column(table, COLUMN)
