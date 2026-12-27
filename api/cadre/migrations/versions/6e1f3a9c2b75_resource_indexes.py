"""resource indexes

Revision ID: 6e1f3a9c2b75
Revises: c4e9a1b62d58
Create Date: 2026-12-26 23:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "6e1f3a9c2b75"
down_revision: str | Sequence[str] | None = "c4e9a1b62d58"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BY_ID = ("person", "position", "body", "territory")
BY_CODE = ("position_type", "body_type")
# The territory columns of each resource that has any.
SCOPES = {
    "person": ("territory_ids", "country_ids"),
    "position": ("territory_ids",),
    "body": ("territory_ids",),
    "territory": ("territory_ids",),
}
INTEGERS = postgresql.ARRAY(sa.Integer())
TEXTS = postgresql.ARRAY(sa.Text())
NOW = sa.func.now()


def upgrade() -> None:
    for resource in (*BY_ID, *BY_CODE):
        name = f"{resource}_index"
        address = "id" if resource in BY_ID else "code"
        key = sa.Integer() if resource in BY_ID else sa.Text()
        op.create_table(
            name,
            sa.Column("key", key, autoincrement=False, nullable=False),
            sa.Column("words", postgresql.TSVECTOR(), nullable=False),
            *(
                sa.Column(scope, INTEGERS, nullable=False)
                for scope in SCOPES.get(resource, ())
            ),
            sa.Column("adjacent", TEXTS, nullable=False),
            sa.Column(
                "indexed_at",
                sa.DateTime(timezone=True),
                server_default=NOW,
                nullable=False,
            ),
            sa.PrimaryKeyConstraint("key", name=op.f(f"pk_{name}")),
            sa.ForeignKeyConstraint(
                ["key"],
                [f"{resource}.{address}"],
                name=op.f(f"fk_{name}_key_{resource}"),
                ondelete="CASCADE",
            ),
        )
        op.create_index(f"ix_{name}_words", name, ["words"], postgresql_using="gin")
    op.create_table(
        "word",
        sa.Column("resource", sa.Text(), nullable=False),
        sa.Column("word", sa.Text(), nullable=False),
        sa.Column("uses", sa.Integer(), nullable=False),
        sa.Column("rarity", sa.REAL(), nullable=False),
        sa.PrimaryKeyConstraint("resource", "word", name=op.f("pk_word")),
    )
    # The old rows keep searches answered until the next reprocess, which takes each
    # for stale, writes it anew and counts the words.
    for resource in (*BY_ID, *BY_CODE):
        address = "id" if resource in BY_ID else "code"
        old = "key::integer" if resource in BY_ID else "key"
        scopes = "".join(f"{scope}, " for scope in SCOPES.get(resource, ()))
        op.execute(
            f"INSERT INTO {resource}_index "
            f"(key, words, {scopes}adjacent, indexed_at) "
            f"SELECT {old}, text, {scopes}adjacent, 'epoch' "
            f"FROM reconcile WHERE resource = '{resource}' "
            f"AND {old} IN (SELECT {address} FROM {resource})"
        )
    op.drop_table("reconcile")


def downgrade() -> None:
    op.create_table(
        "reconcile",
        sa.Column("resource", sa.Text(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("text", postgresql.TSVECTOR(), nullable=False),
        sa.Column("territory_ids", INTEGERS, nullable=False),
        sa.Column("country_ids", INTEGERS, server_default="{}", nullable=False),
        sa.Column("adjacent", TEXTS, nullable=False),
        sa.Column(
            "indexed_at",
            sa.DateTime(timezone=True),
            server_default=NOW,
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("resource", "key", name=op.f("pk_reconcile")),
    )
    for column in ("text", "territory_ids", "country_ids", "adjacent"):
        op.create_index(
            f"ix_reconcile_{column}", "reconcile", [column], postgresql_using="gin"
        )
    op.drop_table("word")
    for resource in (*BY_ID, *BY_CODE):
        op.drop_table(f"{resource}_index")
