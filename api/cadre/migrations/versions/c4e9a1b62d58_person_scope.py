"""person scope

Revision ID: c4e9a1b62d58
Revises: 8d2b7c41f9a3
Create Date: 2026-12-20 16:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c4e9a1b62d58"
down_revision: str | Sequence[str] | None = "8d2b7c41f9a3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("person", sa.Column("out_of_scope_since", sa.Date(), nullable=True))
    # Every person counts from their creation; the sweep clears the date for
    # those a tenure puts in scope.
    op.execute("UPDATE person SET out_of_scope_since = created_at::date")
    op.alter_column(
        "person", "out_of_scope_since", server_default=sa.func.current_date()
    )
    op.execute("UPDATE person SET status = 'pending' WHERE status = 'grace'")
    op.execute("UPDATE person SET status = 'removed' WHERE status = 'lapsed'")
    op.alter_column("person", "status", server_default="pending")


def downgrade() -> None:
    op.alter_column("person", "status", server_default="grace")
    op.execute("UPDATE person SET status = 'grace' WHERE status = 'pending'")
    op.execute("UPDATE person SET status = 'lapsed' WHERE status = 'removed'")
    op.drop_column("person", "out_of_scope_since")
