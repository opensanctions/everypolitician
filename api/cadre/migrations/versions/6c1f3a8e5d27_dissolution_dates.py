"""dissolution dates

Revision ID: 6c1f3a8e5d27
Revises: ab529ad77a91
Create Date: 2026-12-20 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "6c1f3a8e5d27"
down_revision: str | Sequence[str] | None = "ab529ad77a91"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("body", sa.Column("dissolution_date", sa.Text(), nullable=True))
    op.add_column("position", sa.Column("dissolution_date", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("position", "dissolution_date")
    op.drop_column("body", "dissolution_date")
