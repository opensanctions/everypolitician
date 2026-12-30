"""after office maximum

Revision ID: 8d2b7c41f9a3
Revises: 6c1f3a8e5d27
Create Date: 2026-12-20 15:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "8d2b7c41f9a3"
down_revision: str | Sequence[str] | None = "6c1f3a8e5d27"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("rule", "max_retention", new_column_name="after_office_maximum")


def downgrade() -> None:
    op.alter_column("rule", "after_office_maximum", new_column_name="max_retention")
