"""Writing a resource's reconcile index row from its names, keys and neighbours."""

from collections import Counter, defaultdict
from collections.abc import Collection, Mapping, Sequence
from typing import Any, NamedTuple

from followthemoney.types import registry
from sqlalchemy import Column, RowMapping, Table, Text, cast, func, select
from sqlalchemy.dialects.postgresql import TSVECTOR, insert
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.keys import NAMESPACE_EP
from cadre.logic.coded import drop_index_row
from cadre.logic.fact import fact_values, list_properties, record_join
from cadre.logic.reconcile.text import fold, weigh
from cadre.logic.record import person_record_join, position_record_join
from cadre.model import (
    INDEXES,
    PersonStatus,
    Rank,
    body_table,
    body_type_table,
    fact_table,
    person_table,
    position_table,
    position_type_table,
    record_table,
    tenure_table,
    territory_table,
)

# How often a word is counted for a type at most: Postgres hardly tells more apart.
MOST_USES = 20
# The words a type keeps, most used first: the names of thirty thousand mayors are
# mostly places, and a tsvector holds at most a megabyte.
TYPE_WORDS = 5000
# The person properties naming a country the person is of, unlike a birth country or
# a loose link to one.
PERSON_COUNTRIES = ("nationality", "citizenship")


def adjacent_ref(resource: str, key: int | str) -> str:
    return f"{resource}:{key}"


async def upsert_row(
    conn: AsyncConnection,
    resource: str,
    key: int | str,
    words: Mapping[str, str],
    adjacent: Collection[str] = (),
    **scopes: Collection[int],
) -> None:
    """Write an index row; `scopes` are the territory columns the resource has."""
    index = INDEXES[resource]
    # Spelt out rather than parsed from text, so that a word's places say what we
    # mean them to. A folded word is letters and digits and needs no quoting.
    vector = " ".join(f"{word}:{places}" for word, places in words.items())
    values: dict[str, Any] = {
        "words": cast(cast(vector, Text), TSVECTOR),
        "adjacent": sorted(set(adjacent)),
        **{name: sorted(set(ids)) for name, ids in scopes.items()},
    }
    stmt = insert(index).values(key=key, **values)
    stmt = stmt.on_conflict_do_update(
        index_elements=[index.c.key],
        set_={
            **{name: stmt.excluded[name] for name in values},
            "indexed_at": func.now(),
        },
    )
    await conn.execute(stmt)


async def live_row(
    conn: AsyncConnection, table: Table, resource_id: int
) -> RowMapping | None:
    """Return the row of a record-addressed resource, or None if gone or merged away."""
    stmt = select(table).where(
        table.c.id == resource_id, table.c.merged_into_id.is_(None)
    )
    row = (await conn.execute(stmt)).one_or_none()
    return None if row is None else row._mapping


async def coded_row(
    conn: AsyncConnection, table: Table, code: str
) -> RowMapping | None:
    row = (await conn.execute(select(table).where(table.c.code == code))).one_or_none()
    return None if row is None else row._mapping


async def label_of(
    conn: AsyncConnection, table: Table, key: int | str | None
) -> list[str]:
    """Return the label of the row with the id or code, as a list of none or one."""
    if key is None:
        return []
    column = table.c.id if isinstance(key, int) else table.c.code
    label = await conn.scalar(select(table.c.label).where(column == key))
    return [] if label is None else [label]


async def record_keys(
    conn: AsyncConnection, resource: str, resource_id: int
) -> list[str]:
    """Return the keys of a resource's records, except its own serial id."""
    stmt = select(record_table.c.key).where(
        record_table.c.resource == resource,
        record_table.c.resource_id == resource_id,
        record_table.c.namespace != NAMESPACE_EP,
    )
    return list((await conn.scalars(stmt)).all())


class Names(NamedTuple):
    names: list[str]
    others: list[str]


def name_values(resource: str, facts: Mapping[str, Sequence[str]]) -> Names:
    """Split a resource's facts into its names and its other name-type values.

    Every name-type property of the resource's schemata counts (`alias`, `weakAlias`,
    `previousName`, `abbreviation`): a job may write any of them, and each is a name
    of the thing. Identifiers stay out, since the record keys already cover them.
    """
    names: list[str] = []
    others: list[str] = []
    for prop in name_properties(resource):
        found = facts.get(prop, [])
        (names if prop == "name" else others).extend(str(v) for v in found)
    return Names(names, others)


class Held(NamedTuple):
    position_id: int
    label: str
    territory_id: int


async def positions_held(conn: AsyncConnection, person_id: int) -> list[Held]:
    """List the live positions a person's live tenures name, whatever their status.

    A past holder is still a signal for reconciliation.
    """
    tenure, position = tenure_table, position_table
    persons = record_table.alias("persons")
    positions = record_table.alias("positions")
    stmt = (
        select(position.c.id, position.c.label, position.c.territory_id)
        .distinct()
        .select_from(
            tenure.join(persons, person_record_join(persons))
            .join(positions, position_record_join(positions))
            .join(position, position.c.id == positions.c.resource_id)
        )
        .where(
            persons.c.resource_id == person_id,
            tenure.c.merged_into_id.is_(None),
            position.c.merged_into_id.is_(None),
        )
        .order_by(position.c.id)
    )
    return [Held(*row) for row in await conn.execute(stmt)]


# A removed or suppressed person stays out even when a job has sent a name since
# the sweep deleted theirs. A restricted one stays in: with a dispute open, new
# data must still land on the right person.
INDEXABLE_PERSON_STATUSES = (
    PersonStatus.active,
    PersonStatus.pending,
    PersonStatus.restricted,
)


async def index_person(conn: AsyncConnection, person_id: int) -> None:
    """Refresh a person's index row, or drop it if the person is gone or merged away.

    Only a named person whose data cadre holds can be reconciled. Jobs can still
    reach everyone by their records.
    """
    resource = person_table.name
    row = await live_row(conn, person_table, person_id)
    if (
        row is None
        or row["label"] is None
        or row["status"] not in INDEXABLE_PERSON_STATUSES
    ):
        await drop_index_row(conn, resource, person_id)
        return
    facts = await fact_values(conn, resource, person_id)
    named = name_values(resource, facts)
    held = await positions_held(conn, person_id)
    parts = {
        "A": [row["label"], *named.names],
        "B": named.others,
        "C": await record_keys(conn, resource, person_id),
        "D": [h.label for h in held],
    }
    adjacent = [adjacent_ref(position_table.name, h.position_id) for h in held]
    codes = {str(v) for prop in PERSON_COUNTRIES for v in facts.get(prop, [])}
    codes |= await position_countries(conn, [h.position_id for h in held])
    await upsert_row(
        conn,
        resource,
        person_id,
        weigh(parts),
        adjacent,
        territory_ids=[h.territory_id for h in held],
        country_ids=await territories_of_codes(conn, codes),
    )


async def countries_of_persons(
    conn: AsyncConnection, person_ids: Collection[int]
) -> dict[int, list[int]]:
    """Return the countries each person's index row holds; a person without one has
    none, as a slimmed person."""
    if not person_ids:
        return {}
    index = INDEXES[person_table.name]
    stmt = select(index.c.key, index.c.country_ids).where(
        index.c.key.in_(sorted(person_ids)),
    )
    return {row.key: list(row.country_ids) for row in await conn.execute(stmt)}


async def position_countries(
    conn: AsyncConnection, position_ids: Collection[int]
) -> set[str]:
    """Return the country codes the positions' live, undeprecated facts give.

    A position's `country` is derived from its territory chain, so this is the
    country an office lies in, read without walking the chains again.
    """
    if not position_ids:
        return set()
    stmt = (
        select(fact_table.c.value)
        .select_from(fact_table.join(record_table, record_join()))
        .where(
            record_table.c.resource == position_table.name,
            record_table.c.resource_id.in_(sorted(position_ids)),
            fact_table.c.property == "country",
            fact_table.c.deleted_at.is_(None),
            fact_table.c.rank != Rank.deprecated.value,
        )
    )
    return set((await conn.scalars(stmt)).all())


async def territories_of_codes(
    conn: AsyncConnection, codes: Collection[str]
) -> list[int]:
    """Return the live territories with these codes; a code cadre lacks is dropped."""
    if not codes:
        return []
    stmt = select(territory_table.c.id).where(
        territory_table.c.code.in_(sorted(codes)),
        territory_table.c.merged_into_id.is_(None),
    )
    return list((await conn.scalars(stmt)).all())


async def index_position(conn: AsyncConnection, position_id: int) -> None:
    """Refresh a position's index row, or drop it if the position is gone or merged."""
    resource = position_table.name
    row = await live_row(conn, position_table, position_id)
    if row is None:
        await drop_index_row(conn, resource, position_id)
        return
    facts = await fact_values(conn, resource, position_id)
    named = name_values(resource, facts)
    body_id, type_code = row["body_id"], row["position_type_code"]
    parts = {
        "A": [row["label"], *named.names],
        "B": named.others,
        "C": await record_keys(conn, resource, position_id),
        "D": await label_of(conn, body_table, body_id)
        + await label_of(conn, position_type_table, type_code)
        + await label_of(conn, territory_table, row["receiving_territory_id"]),
    }
    adjacent: list[str] = []
    if body_id is not None:
        adjacent.append(adjacent_ref(body_table.name, body_id))
    if type_code is not None:
        adjacent.append(adjacent_ref(position_type_table.name, type_code))
    await upsert_row(
        conn,
        resource,
        position_id,
        weigh(parts),
        adjacent,
        territory_ids=[row["territory_id"]],
    )


async def index_body(conn: AsyncConnection, body_id: int) -> None:
    """Refresh a body's index row, or drop it if the body is gone or merged away."""
    resource = body_table.name
    row = await live_row(conn, body_table, body_id)
    if row is None:
        await drop_index_row(conn, resource, body_id)
        return
    facts = await fact_values(conn, resource, body_id)
    named = name_values(resource, facts)
    parent_id, type_code = row["parent_id"], row["body_type_code"]
    positions = select(position_table.c.id, position_table.c.label).where(
        position_table.c.body_id == body_id, position_table.c.merged_into_id.is_(None)
    )
    held = [(r.id, r.label) for r in await conn.execute(positions)]
    parts = {
        "A": [row["label"], *named.names],
        "B": named.others,
        "C": await record_keys(conn, resource, body_id),
        "D": await label_of(conn, body_table, parent_id)
        + await label_of(conn, body_type_table, type_code)
        + await label_of(conn, territory_table, row["receiving_territory_id"])
        + [label for _, label in held],
    }
    adjacent = [adjacent_ref(position_table.name, id) for id, _ in held]
    if parent_id is not None:
        adjacent.append(adjacent_ref(body_table.name, parent_id))
    if type_code is not None:
        adjacent.append(adjacent_ref(body_type_table.name, type_code))
    await upsert_row(
        conn,
        resource,
        body_id,
        weigh(parts),
        adjacent,
        territory_ids=[row["territory_id"]],
    )


async def index_territory(conn: AsyncConnection, territory_id: int) -> None:
    """Refresh a territory's index row, or drop it if the territory is merged away."""
    resource = territory_table.name
    row = await live_row(conn, territory_table, territory_id)
    if row is None:
        await drop_index_row(conn, resource, territory_id)
        return
    facts = await fact_values(conn, resource, territory_id)
    named = name_values(resource, facts)
    parent_id = row["parent_id"]
    codes = [] if row["code"] is None else [row["code"]]
    parts = {
        "A": [row["label"], *named.names],
        "B": codes + named.others,
        "C": await record_keys(conn, resource, territory_id),
        "D": await label_of(conn, territory_table, parent_id),
    }
    adjacent: list[str] = []
    if parent_id is not None:
        adjacent.append(adjacent_ref(resource, parent_id))
    await upsert_row(
        conn,
        resource,
        territory_id,
        weigh(parts),
        adjacent,
        territory_ids=[territory_id],
    )


async def index_coded(
    conn: AsyncConnection, table: Table, code: str, aligned: Column[str | None]
) -> None:
    """Refresh a type's row from its own texts and the names of what is aligned to it.

    Finding a type is a classification, so its words are those of its examples, each
    placed as often as they use it: a mayor's town says less about mayors than "mayor".
    """
    row = await coded_row(conn, table, code)
    if row is None:
        await drop_index_row(conn, table.name, code)
        return
    uses = await words_of_aligned(conn, aligned, code)
    for own in (row["label"], code, *row["examples"], row["description"] or ""):
        uses.update(set(fold(own)))
    words = {
        word: ",".join(f"{place}A" for place in range(1, min(count, MOST_USES) + 1))
        for word, count in uses.most_common(TYPE_WORDS)
    }
    await upsert_row(conn, table.name, code, words)


async def words_of_aligned(
    conn: AsyncConnection, aligned: Column[str | None], code: str
) -> Counter[str]:
    """Count the positions or bodies aligned to a type that use each word in a name.

    One with names in thirty languages counts once per word, like any other.
    """
    table = aligned.table
    live = (aligned == code, table.c.merged_into_id.is_(None))
    named = (
        select(table.c.id, fact_table.c.value)
        .select_from(
            table.join(
                record_table,
                (record_table.c.resource == table.name)
                & (record_table.c.resource_id == table.c.id),
            ).join(fact_table, record_join())
        )
        .where(
            *live,
            fact_table.c.property.in_(name_properties(table.name)),
            fact_table.c.deleted_at.is_(None),
            fact_table.c.rank != Rank.deprecated.value,
        )
    )
    words: defaultdict[int, set[str]] = defaultdict(set)
    for stmt in (select(table.c.id, table.c.label).where(*live), named):
        for id, value in await conn.execute(stmt):
            words[id].update(fold(value))
    return Counter(word for used in words.values() for word in used)


def name_properties(resource: str) -> list[str]:
    """List the properties of a resource that hold a name of it."""
    found = list_properties(resource)
    return [prop.name for prop in found if prop.type == registry.name]


async def index_body_type(conn: AsyncConnection, code: str) -> None:
    """Refresh a body type's index row, or drop it if the type is gone."""
    await index_coded(conn, body_type_table, code, body_table.c.body_type_code)


async def index_position_type(conn: AsyncConnection, code: str) -> None:
    """Refresh a position type's index row, or drop it if the type is gone."""
    aligned = position_table.c.position_type_code
    await index_coded(conn, position_type_table, code, aligned)
