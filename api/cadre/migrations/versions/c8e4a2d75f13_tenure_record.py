"""tenure record

Revision ID: c8e4a2d75f13
Revises: b3d9f1c64a27
Create Date: 2026-12-31 13:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c8e4a2d75f13"
down_revision: str | Sequence[str] | None = "b3d9f1c64a27"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ENDS = "person_namespace, person_key, position_namespace, position_key"


def upgrade() -> None:
    op.create_table(
        "tenure_record",
        sa.Column("resource", sa.Text(), server_default="tenure", nullable=False),
        sa.Column("namespace", sa.Text(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("person_namespace", sa.Text(), nullable=False),
        sa.Column("person_key", sa.Text(), nullable=False),
        sa.Column("position_namespace", sa.Text(), nullable=False),
        sa.Column("position_key", sa.Text(), nullable=False),
        sa.Column(
            "written_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["resource", "namespace", "key"],
            ["record.resource", "record.namespace", "record.key"],
            name=op.f("fk_tenure_record_resource_record"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "resource", "namespace", "key", name=op.f("pk_tenure_record")
        ),
    )
    for end in ("person", "position"):
        op.create_index(
            f"ix_tenure_record_{end}",
            "tenure_record",
            [f"{end}_namespace", f"{end}_key"],
        )
    # Only what is certain: a tenure that absorbed another no longer says which of
    # its records named which ends. The `ep` record speaks for a tenure without others.
    op.execute(
        f"""
        INSERT INTO tenure_record (namespace, key, {ENDS}, written_at)
        SELECT r.namespace, r.key, {ENDS}, r.updated_at
        FROM tenure t
        JOIN record r ON r.resource = 'tenure' AND r.resource_id = t.id
        WHERE t.merged_into_id IS NULL
        AND NOT EXISTS (SELECT 1 FROM tenure m WHERE m.merged_into_id = t.id)
        AND (
            r.namespace <> 'ep'
            OR NOT EXISTS (
                SELECT 1 FROM record o
                WHERE o.resource = 'tenure' AND o.resource_id = t.id
                AND o.namespace <> 'ep'
            )
        )
        """
    )


def downgrade() -> None:
    op.drop_table("tenure_record")
