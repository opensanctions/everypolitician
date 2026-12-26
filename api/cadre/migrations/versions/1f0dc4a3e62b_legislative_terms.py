"""legislative terms

Revision ID: 1f0dc4a3e62b
Revises: 7c2e9d4a1b58
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "1f0dc4a3e62b"
down_revision: str | Sequence[str] | None = "7c2e9d4a1b58"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "term",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "body_id",
            sa.Integer(),
            sa.ForeignKey("body.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("label", sa.Text()),
        sa.Column("start_date", sa.Text(), nullable=False),
        sa.Column("end_date", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("body_id", "start_date"),
    )


def downgrade() -> None:
    op.drop_table("term")
