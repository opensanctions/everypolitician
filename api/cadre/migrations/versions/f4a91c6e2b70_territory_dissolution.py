"""territory dissolution date

Revision ID: f4a91c6e2b70
Revises: e5b7c3a91d48
Create Date: 2027-01-01 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f4a91c6e2b70"
down_revision: str | Sequence[str] | None = "e5b7c3a91d48"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("territory", sa.Column("dissolution_date", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("territory", "dissolution_date")
