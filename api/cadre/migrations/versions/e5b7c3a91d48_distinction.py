"""distinction

Revision ID: e5b7c3a91d48
Revises: c8e4a2d75f13
Create Date: 2026-12-31 14:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e5b7c3a91d48"
down_revision: str | Sequence[str] | None = "c8e4a2d75f13"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "distinction",
        sa.Column("resource", sa.Text(), nullable=False),
        sa.Column("low_id", sa.Integer(), nullable=False),
        sa.Column("high_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("low_id < high_id", name=op.f("ck_distinction_ordered")),
        sa.PrimaryKeyConstraint(
            "resource", "low_id", "high_id", name=op.f("pk_distinction")
        ),
    )
    op.create_index("ix_distinction_high_id", "distinction", ["resource", "high_id"])


def downgrade() -> None:
    op.drop_table("distinction")
