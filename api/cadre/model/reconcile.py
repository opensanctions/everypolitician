from typing import Any

import sqlalchemy as sa
from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, Table, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR

from cadre.model.base import metadata
from cadre.model.body import body_table
from cadre.model.person import person_table
from cadre.model.position import position_table
from cadre.model.territory import territory_table
from cadre.model.types import body_type_table, position_type_table


def index_table(resource: Table, *scopes: Column[Any]) -> Table:
    """Declare the index of a resource: a row per live one, holding what a candidate
    lookup searches, filters and boosts on.

    Derived from the resource, its facts, its records and its neighbours; never
    written by a job. A table of its own, since a refresh would otherwise rewrite and
    lock the resource's row. The `scopes` are the territory columns that only some
    resources have.
    """
    name = f"{resource.name}_index"
    [address] = resource.primary_key.columns
    return Table(
        name,
        metadata,
        # The resource's own address: its id, or the code of a type.
        Column(
            "key",
            address.type,
            ForeignKey(address, ondelete="CASCADE"),
            primary_key=True,
            autoincrement=False,
        ),
        # Each word once, under the weight of the strongest place it was found.
        Column("words", TSVECTOR, nullable=False),
        *scopes,
        # Neighbours as `resource:id` strings, so one row can point at several types.
        Column("adjacent", ARRAY(Text), nullable=False),
        Column(
            "indexed_at",
            DateTime(timezone=True),
            nullable=False,
            server_default=func.now(),
        ),
        Index(f"ix_{name}_words", "words", postgresql_using="gin"),
    )


def territory_ids() -> Column[Any]:
    """Declare the resource's own territories; a query expands the hierarchy."""
    return Column("territory_ids", ARRAY(Integer), nullable=False)


def country_ids() -> Column[Any]:
    """Declare the countries a person is of, for the person list's filter.

    Those their nationality and citizenship facts name, and those their offices lie
    in. Reconcile does not filter on them.
    """
    return Column("country_ids", ARRAY(Integer), nullable=False)


INDEXES = {
    person_table.name: index_table(person_table, territory_ids(), country_ids()),
    position_table.name: index_table(position_table, territory_ids()),
    body_table.name: index_table(body_table, territory_ids()),
    territory_table.name: index_table(territory_table, territory_ids()),
    position_type_table.name: index_table(position_type_table),
    body_type_table.name: index_table(body_type_table),
}

# How many rows of a resource's index use each word: what makes a word rare, and the
# list of the words there are. Recounted by the sweep, so a new word is missing until
# then.
word_table = Table(
    "word",
    metadata,
    Column("resource", Text, primary_key=True),
    Column("word", Text, primary_key=True),
    Column("uses", Integer, nullable=False),
    # How much a match on the word counts: 0 for one that every row uses.
    Column("rarity", sa.REAL, nullable=False),
)
