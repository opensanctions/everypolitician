"""reconcile country ids

Revision ID: 7c2e9d4a1b58
Revises: 04103ccc3f06
Create Date: 2026-12-13 14:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "7c2e9d4a1b58"
down_revision: str | Sequence[str] | None = "04103ccc3f06"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "reconcile",
        sa.Column(
            "country_ids",
            postgresql.ARRAY(sa.Integer()),
            nullable=False,
            server_default="{}",
        ),
    )
    op.create_index(
        "ix_reconcile_country_ids",
        "reconcile",
        ["country_ids"],
        postgresql_using="gin",
    )
    # No person's timestamp shows the new column: marking their rows stale makes the
    # next sweep fill it.
    op.execute(
        "UPDATE reconcile SET indexed_at = '-infinity' WHERE resource = 'person'"
    )


def downgrade() -> None:
    op.drop_index("ix_reconcile_country_ids", table_name="reconcile")
    op.drop_column("reconcile", "country_ids")
