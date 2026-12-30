"""merge and record indexes

Revision ID: 04103ccc3f06
Revises: 015ba75e1301
Create Date: 2026-12-13 11:47:35.762140
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "04103ccc3f06"
down_revision: str | Sequence[str] | None = "015ba75e1301"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("territory", "body", "position", "person", "tenure")


def upgrade() -> None:
    for table in TABLES:
        op.create_index(
            f"ix_{table}_merged_into_id",
            table,
            ["merged_into_id"],
            postgresql_where=sa.text("merged_into_id IS NOT NULL"),
        )
    # Autogenerate does not compare included columns, so the change is by hand.
    op.drop_index("ix_record_resource_id", table_name="record")
    op.create_index(
        "ix_record_resource_id",
        "record",
        ["resource", "resource_id"],
        postgresql_include=["namespace", "key"],
    )


def downgrade() -> None:
    op.drop_index("ix_record_resource_id", table_name="record")
    op.create_index("ix_record_resource_id", "record", ["resource", "resource_id"])
    for table in TABLES:
        op.drop_index(f"ix_{table}_merged_into_id", table_name=table)
