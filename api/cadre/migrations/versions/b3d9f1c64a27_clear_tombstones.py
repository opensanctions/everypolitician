"""clear tombstones and log repointed rows

Revision ID: b3d9f1c64a27
Revises: d7f2c8a45e16
Create Date: 2026-12-31 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b3d9f1c64a27"
down_revision: str | Sequence[str] | None = "d7f2c8a45e16"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "audit_event",
        sa.Column("repointed", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    for table in ("territory", "body", "position"):
        op.execute(f"UPDATE {table} SET label = '' WHERE merged_into_id IS NOT NULL")
    op.execute(
        "UPDATE person SET label = NULL, birth_date = NULL, death_date = NULL "
        "WHERE merged_into_id IS NOT NULL"
    )


def downgrade() -> None:
    # What the tombstones held is gone.
    op.drop_column("audit_event", "repointed")
