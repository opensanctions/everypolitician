"""Start new people in grace.

Revision ID: ab529ad77a91
Revises: 1f0dc4a3e62b
"""

from collections.abc import Sequence

from alembic import op

revision: str = "ab529ad77a91"
down_revision: str | Sequence[str] | None = "1f0dc4a3e62b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("person", "status", server_default="grace")


def downgrade() -> None:
    op.alter_column("person", "status", server_default="active")
    op.execute("UPDATE person SET status = 'lapsed' WHERE status = 'grace'")
