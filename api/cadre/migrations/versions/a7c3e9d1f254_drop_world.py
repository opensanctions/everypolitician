"""drop world

Revision ID: a7c3e9d1f254
Revises: f4a91c6e2b70
Create Date: 2027-01-01 23:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7c3e9d1f254"
down_revision: str | Sequence[str] | None = "f4a91c6e2b70"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_table("world")


def downgrade() -> None:
    op.create_table(
        "world",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_world")),
    )
    op.execute("INSERT INTO world (id, version) VALUES (1, 1)")
