"""Facts: per-property values of a resource, attached to one of its records.

Writes are inline with a resource write and only ever add. A fact's identity is its
claim, the property, value and lang, within a record and author; its support, the
source URL, origin, rank and original value, is refreshed in place when the claim is
sent again, and anything else is a new row. Retiring is a separate call that sets
`deleted_at` and keeps the row, and needs `write` on the fact's resource. Whether
some may retire only their own facts is deferred.
"""

from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Self

from followthemoney import model
from followthemoney.property import Property
from followthemoney.types import registry
from rigour.langs import LangStr
from sqlalchemy import (
    ColumnElement,
    Table,
    and_,
    delete,
    func,
    insert,
    select,
    tuple_,
    update,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.authz import Action, Authz, Resource
from cadre.exc import InvalidWrite, NotFound
from cadre.logic.record import get_record, mark_changed
from cadre.model import (
    Fact,
    Rank,
    body_table,
    fact_table,
    person_table,
    position_table,
    record_table,
    tenure_table,
    territory_table,
)
from cadre.shapes.common import RecordRef
from cadre.shapes.fact import FactRead, FactsRead, FactsWrite, RecordFactRead

# The FtM schemata whose properties a resource's facts may use, tried in order.
SCHEMATA: dict[str, list[str]] = {
    territory_table.name: ["Territory"],
    body_table.name: ["Organization", "Company"],
    position_table.name: ["Position"],
    person_table.name: ["Person"],
    tenure_table.name: ["Occupancy"],
}
TABLES: dict[str, Table] = {
    t.name: t
    for t in (territory_table, body_table, position_table, person_table, tenure_table)
}
# Properties cadre derives itself, each with the field of the write that feeds it; a
# write may not assert them.
DERIVED: dict[str, dict[str, str]] = {
    position_table.name: {"country": "territory", "subnationalArea": "territory"},
}
# Properties no resource takes as a fact.
REFUSED: frozenset[str] = frozenset(
    {
        # Computed from the regimes, rules and types, and stated by the export.
        "pepRegimeId",
        "pepRuleId",
        "topics",
        # Sensitive personal data that cadre does not hold.
        "ethnicity",
        "religion",
    }
)


@dataclass(frozen=True)
class FactRow:
    """One fact as it is stored on a record: a claim, and the support behind it."""

    prop: str
    value: str
    lang: str | None = None
    # The value as sent, where cleaning changed it.
    original_value: str | None = None
    source_url: str | None = None
    origin: str | None = None
    rank: Rank = Rank.unsourced

    @classmethod
    def of(cls, row: Any) -> Self:
        """Read the claim and support from a row of the fact table."""
        return cls(
            prop=row.property,
            value=row.value,
            lang=row.lang,
            original_value=row.original_value,
            source_url=row.source_url,
            origin=row.origin,
            rank=Rank(row.rank),
        )

    @property
    def claim(self) -> tuple[str, str, str | None]:
        """What the fact says: within one record and author, its identity."""
        return (self.prop, self.value, self.lang)

    @property
    def support(self) -> dict[str, Any]:
        """The evidence behind the claim, as columns: the latest write's replaces it."""
        return {
            "original_value": self.original_value,
            "source_url": self.source_url,
            "origin": self.origin,
            "rank": self.rank.value,
        }

    @property
    def columns(self) -> dict[str, Any]:
        claim = {"property": self.prop, "value": self.value, "lang": self.lang}
        return {**claim, **self.support}


def get_property(resource: str, name: str) -> Property:
    """Return the FtM property a fact of the resource may use, or raise."""
    loc = ("body", "facts", name)
    source = DERIVED.get(resource, {}).get(name)
    if source is not None:
        msg = f"Property {name!r} of a {resource} is derived; set `{source}` instead"
        raise InvalidWrite(msg, loc=loc)
    if name in REFUSED:
        raise InvalidWrite(f"Property {name!r} is not accepted as a fact", loc=loc)
    for schema_name in SCHEMATA[resource]:
        schema = model.get(schema_name)
        prop = None if schema is None else schema.get(name)
        if prop is None or prop.stub:
            continue
        if prop.type == registry.entity:
            msg = f"Property {name!r} is a relation, which is not a fact"
            raise InvalidWrite(msg, loc=loc)
        return prop
    raise InvalidWrite(f"No property {name!r} on a {resource}", loc=loc)


def list_properties(resource: str, derived: bool = False) -> list[Property]:
    """List the FtM properties a fact of the resource may use, by name, as
    `get_property` accepts them.

    With `derived`, the properties cadre derives are listed too, for a reader that
    shows facts by their property's type rather than one that writes them.
    """
    found: dict[str, Property] = {}
    excluded = set(REFUSED)
    if not derived:
        excluded.update(DERIVED.get(resource, {}))
    for schema_name in SCHEMATA[resource]:
        schema = model.get(schema_name)
        for prop in [] if schema is None else schema.properties.values():
            if prop.stub or prop.type == registry.entity or prop.name in excluded:
                continue
            found.setdefault(prop.name, prop)
    return sorted(found.values(), key=lambda prop: prop.name)


def clean_facts(resource: str, facts: FactsWrite) -> list[FactRow]:
    """Check and clean the facts of a write into rows, rejecting it whole.

    A lang is normalised to one of FollowTheMoney's language codes, so `de` and
    `deu` make one claim; a lang outside that list is refused. `original_value` is the value as sent unless the fact gives one, and null when it
    equals the cleaned value, so it only marks values that cleaning changed.
    """
    rows: list[FactRow] = []
    for name, values in facts.items():
        prop = get_property(resource, name)
        for i, fact in enumerate(values):
            if fact.rank == Rank.derived:
                msg = "Rank 'derived' is cadre's own; a write may not send it"
                raise InvalidWrite(msg, loc=("body", "facts", name, i))
            cleaned = prop.type.clean(fact.value, format=prop.format)
            if cleaned is None:
                msg = f"Not a valid {prop.type.name} for {name!r}: {fact.value!r}"
                raise InvalidWrite(msg, loc=("body", "facts", name, i))
            lang = registry.language.clean(fact.lang) if fact.lang else None
            if fact.lang and lang is None:
                msg = f"Not a known language for {name!r}: {fact.lang!r}"
                raise InvalidWrite(msg, loc=("body", "facts", name, i))
            original = fact.original_value or fact.value
            rows.append(
                FactRow(
                    prop=name,
                    value=cleaned,
                    lang=lang,
                    original_value=None if original == cleaned else original,
                    source_url=fact.source_url,
                    origin=fact.origin,
                    rank=fact.rank,
                )
            )
    return rows


async def add_facts(
    conn: AsyncConnection,
    resource: str,
    ref: RecordRef,
    rows: Sequence[FactRow],
    author: int,
) -> bool:
    """Add facts to a record; returns whether any was new or took new support.

    A claim already live with the same support is bumped, one with other support
    takes the support sent, and the rest are inserted. The first of several rows
    with one claim in a write counts. Set-based where it matters: a job sending
    hundreds of names per resource costs three queries a write, plus one per claim
    whose support changed.
    """
    table = fact_table
    record = {"resource": resource, "namespace": ref.namespace, "key": ref.key}
    stmt = select(table).where(
        *[table.c[name] == value for name, value in record.items()],
        table.c.author == author,
        table.c.deleted_at.is_(None),
    )
    live: dict[tuple[str, str, str | None], tuple[int, dict[str, Any]]] = {}
    for r in await conn.execute(stmt):
        stored = FactRow.of(r)
        live[stored.claim] = (r.id, stored.support)
    seen: set[tuple[str, str, str | None]] = set()
    bumped: set[int] = set()
    refreshed: dict[int, dict[str, Any]] = {}
    new: list[dict[str, Any]] = []
    for row in rows:
        if row.claim in seen:
            continue
        seen.add(row.claim)
        if row.claim not in live:
            new.append({**record, **row.columns, "author": author})
            continue
        fact_id, support = live[row.claim]
        if row.support == support:
            bumped.add(fact_id)
        else:
            refreshed[fact_id] = row.support
    if bumped:
        bump = (
            update(fact_table)
            .where(fact_table.c.id.in_(bumped))
            .values(updated_at=func.now())
        )
        await conn.execute(bump)
    for fact_id, replaced in refreshed.items():
        refresh = (
            update(fact_table)
            .where(fact_table.c.id == fact_id)
            .values(**replaced, updated_at=func.now())
        )
        await conn.execute(refresh)
    if new:
        await conn.execute(insert(fact_table), new)
    return bool(new or refreshed)


# A resource's picking function: from its live values by property and its columns as
# they stand, return the columns it derives. Pure, so a write and a retire share it.
Pick = Callable[[Mapping[str, Sequence[LangStr]], Mapping[str, Any]], dict[str, Any]]


async def retire_derived_facts(
    conn: AsyncConnection,
    table: Table,
    resource_id: int,
    keep: tuple[str, str] | None = None,
) -> bool:
    """Retire a resource's live derived facts, those on the `keep` record excepted.

    For a writer before it derives afresh, and after a merge, which brings the
    loser's derived facts along: `keep` names the survivor's own record. Returns
    whether any were retired.
    """
    records = select(record_table.c.namespace, record_table.c.key).where(
        record_table.c.resource == table.name,
        record_table.c.resource_id == resource_id,
    )
    stmt = (
        update(fact_table)
        .where(
            fact_table.c.resource == table.name,
            tuple_(fact_table.c.namespace, fact_table.c.key).in_(records),
            fact_table.c.rank == Rank.derived.value,
            fact_table.c.deleted_at.is_(None),
        )
        .values(deleted_at=func.now())
        .returning(fact_table.c.id)
    )
    if keep is not None:
        stmt = stmt.where(
            tuple_(fact_table.c.namespace, fact_table.c.key) != tuple_(*keep)
        )
    return (await conn.execute(stmt)).first() is not None


def record_join() -> ColumnElement[bool]:
    return and_(
        fact_table.c.resource == record_table.c.resource,
        fact_table.c.namespace == record_table.c.namespace,
        fact_table.c.key == record_table.c.key,
    )


def pickable(facts: Iterable[FactRow]) -> dict[str, list[LangStr]]:
    """Return the values of a resource's facts that picking works from, by property.

    A value deprecated by anyone blocks every fact with that property and value,
    whoever wrote it and whatever its lang, so that no import reinstates it.
    """
    facts = list(facts)
    blocked = {(f.prop, f.value) for f in facts if f.rank == Rank.deprecated}
    values: dict[str, list[LangStr]] = defaultdict(list)
    for fact in facts:
        if (fact.prop, fact.value) not in blocked:
            values[fact.prop].append(LangStr(fact.value, lang=fact.lang))
    return values


def facts_kept(
    held: Iterable[Fact], ref: RecordRef | None, rows: Iterable[FactRow], author: int
) -> list[FactRow]:
    """Return the facts a resource holds, less the verdicts that a write lifts.

    An author who sends a claim they deprecated again replaces its rank, as
    `add_facts` then does on the record `ref`.
    """
    sent = {row.claim for row in rows}
    kept: list[FactRow] = []
    for fact in held:
        row = FactRow.of(fact)
        own = fact.author == author and (fact.namespace, fact.key) == (
            (ref.namespace, ref.key) if ref is not None else None
        )
        if not (own and row.rank == Rank.deprecated and row.claim in sent):
            kept.append(row)
    return kept


async def fact_values(
    conn: AsyncConnection, resource: str, resource_id: int
) -> dict[str, list[LangStr]]:
    """Return the values picking works from, those of live facts nobody deprecated."""
    return (await fact_values_of(conn, resource, [resource_id]))[resource_id]


async def fact_values_of(
    conn: AsyncConnection, resource: str, ids: Sequence[int]
) -> dict[int, dict[str, list[LangStr]]]:
    """Map each resource to the values picking works from, in one query.

    For a sweep that picks the columns of a batch. Every id given has an entry.
    """
    found: dict[int, list[FactRow]] = {id: [] for id in ids}
    stmt = (
        select(fact_table, record_table.c.resource_id)
        .join(record_table, record_join())
        .where(
            record_table.c.resource == resource,
            record_table.c.resource_id.in_(ids),
            fact_table.c.deleted_at.is_(None),
        )
        .order_by(fact_table.c.property, fact_table.c.id)
    )
    for row in await conn.execute(stmt):
        found[row.resource_id].append(FactRow.of(row))
    return {id: pickable(facts) for id, facts in found.items()}


async def record_fact_values(
    conn: AsyncConnection, resource: str, refs: Collection[RecordRef]
) -> dict[str, list[LangStr]]:
    """Return the values picking works from, of some of a resource's records only.

    For a split, which picks the new resource's columns before the records move.
    """
    table = fact_table
    stmt = (
        select(table)
        .where(
            table.c.resource == resource,
            tuple_(table.c.namespace, table.c.key).in_(
                [(ref.namespace, ref.key) for ref in refs]
            ),
            table.c.deleted_at.is_(None),
        )
        .order_by(table.c.property, table.c.id)
    )
    return pickable([FactRow.of(row) for row in await conn.execute(stmt)])


async def facts_of(conn: AsyncConnection, resource: str, resource_id: int) -> FactsRead:
    """Return the live facts of a resource across all its records, by property."""
    stmt = (
        select(fact_table)
        .join(record_table, record_join())
        .where(
            record_table.c.resource == resource,
            record_table.c.resource_id == resource_id,
            fact_table.c.deleted_at.is_(None),
        )
        .order_by(fact_table.c.property, fact_table.c.id)
    )
    facts: FactsRead = defaultdict(list)
    for row in await conn.execute(stmt):
        fact = Fact(**row._mapping)
        facts[fact.property].append(FactRead.model_validate(fact.model_dump()))
    return dict(facts)


async def live_facts_of(
    conn: AsyncConnection, resource: str, ids: Sequence[int]
) -> dict[int, list[Fact]]:
    """Map each resource to its live facts across all its records, in one query."""
    if not ids:
        return {}
    stmt = (
        select(fact_table, record_table.c.resource_id)
        .join(record_table, record_join())
        .where(
            record_table.c.resource == resource,
            record_table.c.resource_id.in_(ids),
            fact_table.c.deleted_at.is_(None),
        )
        .order_by(fact_table.c.id)
    )
    facts: dict[int, list[Fact]] = defaultdict(list)
    for row in await conn.execute(stmt):
        values = dict(row._mapping)
        facts[values.pop("resource_id")].append(Fact(**values))
    return dict(facts)


async def purge_facts(conn: AsyncConnection, resource: str, resource_id: int) -> None:
    """Delete every fact row on a resource's records, retired ones included.

    For removal, where the data itself must go: retiring keeps the row and its value.
    """
    records = select(record_table.c.namespace, record_table.c.key).where(
        record_table.c.resource == resource,
        record_table.c.resource_id == resource_id,
    )
    await conn.execute(
        delete(fact_table).where(
            fact_table.c.resource == resource,
            tuple_(fact_table.c.namespace, fact_table.c.key).in_(records),
        )
    )


async def list_record_facts(
    conn: AsyncConnection,
    table: Table,
    namespace: str,
    key: str,
    include_deleted: bool = False,
) -> dict[str, list[RecordFactRead]]:
    """Return the facts of one record, by property, the retired ones on request."""
    await require_record(conn, table, namespace, key)
    stmt = (
        select(fact_table)
        .where(
            fact_table.c.resource == table.name,
            fact_table.c.namespace == namespace,
            fact_table.c.key == key,
        )
        .order_by(fact_table.c.property, fact_table.c.id)
    )
    if not include_deleted:
        stmt = stmt.where(fact_table.c.deleted_at.is_(None))
    facts: dict[str, list[RecordFactRead]] = defaultdict(list)
    for row in await conn.execute(stmt):
        fact = Fact(**row._mapping)
        facts[fact.property].append(RecordFactRead.model_validate(fact.model_dump()))
    return dict(facts)


async def require_record(
    conn: AsyncConnection, table: Table, namespace: str, key: str
) -> int:
    record = await get_record(conn, table.name, namespace, key)
    if record is None:
        msg = f"No {table.name} holds the record {namespace}/{key}"
        raise NotFound(msg, loc=("path",))
    return record.resource_id


async def retire_record_fact_rows(
    conn: AsyncConnection, table: Table, namespace: str, key: str
) -> int | None:
    """Retire the live facts of one record; returns its resource's id if any were.

    Leaves picked columns alone: `cadre.logic.retire` repicks them.
    """
    resource_id = await require_record(conn, table, namespace, key)
    stmt = (
        update(fact_table)
        .where(
            fact_table.c.resource == table.name,
            fact_table.c.namespace == namespace,
            fact_table.c.key == key,
            fact_table.c.deleted_at.is_(None),
        )
        .values(deleted_at=func.now())
        .returning(fact_table.c.id)
    )
    if (await conn.execute(stmt)).first() is None:
        return None
    await mark_changed(conn, table, [resource_id])
    return resource_id


async def retire_fact_rows(
    conn: AsyncConnection, authz: Authz, ids: Sequence[int], batch: bool = True
) -> dict[str, set[int]]:
    """Retire facts by id; returns the ids of the resources that lost a fact.

    An unknown id fails them all, a retired one is a no-op. Leaves picked columns
    alone: `cadre.logic.retire` repicks them.

    The caller needs `write` on the resource of every fact, so that one denial
    rejects the whole batch. `batch` places the error of an unknown id on the request
    body's `ids`.
    """
    found = select(fact_table.c.id, fact_table.c.resource).where(
        fact_table.c.id.in_(ids)
    )
    known = {row.id: row.resource for row in await conn.execute(found)}
    for i, fact_id in enumerate(ids):
        if fact_id not in known:
            loc = ("body", "ids", i) if batch else None
            raise NotFound(f"No fact with id {fact_id}", loc=loc)
    for resource in sorted(set(known.values())):
        authz.require(Resource(resource), Action.write)
    stmt = (
        update(fact_table)
        .where(fact_table.c.id.in_(ids), fact_table.c.deleted_at.is_(None))
        .values(deleted_at=func.now())
        .returning(fact_table.c.resource, fact_table.c.namespace, fact_table.c.key)
    )
    retired = {(r.resource, r.namespace, r.key) for r in await conn.execute(stmt)}
    if not retired:
        return {}
    record_key = tuple_(
        record_table.c.resource, record_table.c.namespace, record_table.c.key
    )
    owners = select(record_table.c.resource, record_table.c.resource_id).where(
        record_key.in_(retired)
    )
    changed: dict[str, set[int]] = defaultdict(set)
    for row in await conn.execute(owners):
        changed[row.resource].add(row.resource_id)
    for resource, resource_ids in changed.items():
        await mark_changed(conn, TABLES[resource], sorted(resource_ids))
    return dict(changed)
