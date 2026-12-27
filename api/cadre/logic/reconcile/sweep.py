"""Refreshing index rows that have gone stale, and recounting the words."""

from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import (
    Column,
    ColumnElement,
    Integer,
    Select,
    Table,
    Text,
    delete,
    literal,
    or_,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.reconcile.index import (
    INDEXABLE_PERSON_STATUSES,
    index_body,
    index_body_type,
    index_person,
    index_position,
    index_position_type,
    index_territory,
)
from cadre.logic.record import person_record_join, position_record_join
from cadre.model import (
    INDEXES,
    body_table,
    body_type_table,
    person_table,
    position_table,
    position_type_table,
    record_table,
    tenure_table,
    territory_table,
    word_table,
)

SWEEP_BATCH = 100


def index_join(table: Table) -> Any:
    """Join a resource table to its index rows, which may be missing."""
    index = INDEXES[table.name]
    [address] = table.primary_key.columns
    return table.outerjoin(index, index.c.key == address)


def stale(table: Table, *neighbours: ColumnElement[bool]) -> ColumnElement[bool]:
    """Tell whether a row is missing, or older than its resource or a neighbour."""
    index = INDEXES[table.name]
    conditions = [
        index.c.key.is_(None),
        table.c.changed_at > index.c.indexed_at,
        *neighbours,
    ]
    return or_(*conditions)


def stale_persons() -> Select[int]:
    person, tenure, position = person_table, tenure_table, position_table
    index = INDEXES[person.name]
    persons = record_table.alias("persons")
    positions = record_table.alias("positions")
    named = tenure.join(persons, person_record_join(persons))
    tenure_changed = (
        select(tenure.c.id)
        .select_from(named)
        .where(
            persons.c.resource_id == person.c.id,
            tenure.c.merged_into_id.is_(None),
            tenure.c.changed_at > index.c.indexed_at,
        )
        .exists()
    )
    position_changed = (
        select(tenure.c.id)
        .select_from(
            named.join(positions, position_record_join(positions)).join(
                position, position.c.id == positions.c.resource_id
            )
        )
        .where(
            persons.c.resource_id == person.c.id,
            tenure.c.merged_into_id.is_(None),
            position.c.changed_at > index.c.indexed_at,
        )
        .exists()
    )
    return (
        select(person.c.id)
        .select_from(index_join(person))
        .where(
            person.c.merged_into_id.is_(None),
            person.c.label.is_not(None),
            person.c.status.in_(INDEXABLE_PERSON_STATUSES),
            stale(person, tenure_changed, position_changed),
        )
    )


def stale_positions() -> Select[int]:
    position, index = position_table, INDEXES[position_table.name]
    body = body_table.alias("body")
    position_type = position_type_table.alias("position_type")
    receiving = territory_table.alias("receiving")
    joined = (
        index_join(position)
        .outerjoin(body, body.c.id == position.c.body_id)
        .outerjoin(receiving, receiving.c.id == position.c.receiving_territory_id)
        .outerjoin(position_type, position_type.c.code == position.c.position_type_code)
    )
    return (
        select(position.c.id)
        .select_from(joined)
        .where(
            position.c.merged_into_id.is_(None),
            stale(
                position,
                body.c.changed_at > index.c.indexed_at,
                position_type.c.changed_at > index.c.indexed_at,
                receiving.c.changed_at > index.c.indexed_at,
            ),
        )
    )


def stale_bodies() -> Select[int]:
    body, position, index = body_table, position_table, INDEXES[body_table.name]
    parent = body_table.alias("parent")
    body_type = body_type_table.alias("body_type")
    receiving = territory_table.alias("receiving")
    joined = (
        index_join(body)
        .outerjoin(parent, parent.c.id == body.c.parent_id)
        .outerjoin(receiving, receiving.c.id == body.c.receiving_territory_id)
        .outerjoin(body_type, body_type.c.code == body.c.body_type_code)
    )
    position_changed = (
        select(position.c.id)
        .where(
            position.c.body_id == body.c.id,
            position.c.merged_into_id.is_(None),
            position.c.changed_at > index.c.indexed_at,
        )
        .exists()
    )
    return (
        select(body.c.id)
        .select_from(joined)
        .where(
            body.c.merged_into_id.is_(None),
            stale(
                body,
                parent.c.changed_at > index.c.indexed_at,
                body_type.c.changed_at > index.c.indexed_at,
                receiving.c.changed_at > index.c.indexed_at,
                position_changed,
            ),
        )
    )


def stale_territories() -> Select[int]:
    territory, index = territory_table, INDEXES[territory_table.name]
    parent = territory_table.alias("parent")
    joined = index_join(territory).outerjoin(
        parent, parent.c.id == territory.c.parent_id
    )
    return (
        select(territory.c.id)
        .select_from(joined)
        .where(
            territory.c.merged_into_id.is_(None),
            stale(territory, parent.c.changed_at > index.c.indexed_at),
        )
    )


def stale_coded(table: Table, aligned: Column[str | None]) -> Select[str]:
    index = INDEXES[table.name]
    aligned_changed = (
        select(aligned)
        .where(
            aligned == table.c.code,
            aligned.table.c.merged_into_id.is_(None),
            aligned.table.c.changed_at > index.c.indexed_at,
        )
        .exists()
    )
    return (
        select(table.c.code)
        .select_from(index_join(table))
        .where(stale(table, aligned_changed))
    )


async def reindex[K: (int, str)](
    conn: AsyncConnection,
    key: Column[K],
    stale_keys: Select[K],
    index: Callable[[AsyncConnection, K], Awaitable[None]],
    after: K,
) -> int:
    """Index every key the select names, committing per batch; returns the count."""
    done = 0
    while True:
        stmt = stale_keys.where(key > after).order_by(key).limit(SWEEP_BATCH)
        keys: list[K] = [row[0] for row in await conn.execute(stmt)]
        if not keys:
            return done
        for value in keys:
            await index(conn, value)
            done += 1
        await conn.commit()
        after = keys[-1]


async def reindex_stale(conn: AsyncConnection) -> int:
    """Refresh every index row that is missing or behind its resource or neighbours.

    For `cadre reprocess`: a write refreshes only the row of the resource it writes,
    so a renamed position reaches its holders' rows, and a renamed body its
    positions', only here. Returns how many rows were refreshed.
    """
    done = 0
    done += await reindex(
        conn, territory_table.c.id, stale_territories(), index_territory, 0
    )
    done += await reindex(
        conn,
        body_type_table.c.code,
        stale_coded(body_type_table, body_table.c.body_type_code),
        index_body_type,
        "",
    )
    done += await reindex(
        conn,
        position_type_table.c.code,
        stale_coded(position_type_table, position_table.c.position_type_code),
        index_position_type,
        "",
    )
    done += await reindex(conn, body_table.c.id, stale_bodies(), index_body, 0)
    done += await reindex(
        conn, position_table.c.id, stale_positions(), index_position, 0
    )
    done += await reindex(conn, person_table.c.id, stale_persons(), index_person, 0)
    return done


async def count_words(conn: AsyncConnection) -> None:
    """Count anew how many rows each index has, and how many of them use each word.

    Reads every index, which takes seconds, so it belongs to the sweep and not to a
    write. Only the words whose count moved are written.
    """
    word = word_table
    for resource, index in INDEXES.items():
        counted = text(
            f"SELECT word, ndoc FROM ts_stat('SELECT words FROM {index.name}') "
            f"UNION ALL SELECT '', count(*) FROM {index.name}"
        )
        found = counted.columns(word=Text, ndoc=Integer).cte("found")
        rows = select(literal(resource), found.c.word, found.c.ndoc)
        stmt = insert(word).from_select(["resource", "word", "uses"], rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=[word.c.resource, word.c.word],
            set_={"uses": stmt.excluded.uses},
            where=word.c.uses != stmt.excluded.uses,
        )
        await conn.execute(stmt)
        gone = ~select(found.c.word).where(found.c.word == word.c.word).exists()
        await conn.execute(delete(word).where(word.c.resource == resource, gone))
        await conn.commit()
