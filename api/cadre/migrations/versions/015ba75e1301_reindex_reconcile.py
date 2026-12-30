"""reindex reconcile

Revision ID: 015ba75e1301
Revises: 9e3c5a7b2d14
Create Date: 2026-12-13 12:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "015ba75e1301"
down_revision: str | Sequence[str] | None = "9e3c5a7b2d14"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The folding of the index text changed, which no resource's timestamp shows:
    # marking every row stale makes the next sweep rebuild it, while the old rows
    # keep answering until then.
    op.execute("UPDATE reconcile SET indexed_at = '-infinity'")


def downgrade() -> None:
    pass
