"""What each record of a tenure says its ends are, and picking the tenure's from it."""

from collections.abc import Collection, Iterable, Sequence
from typing import Any, NamedTuple, Self

from sqlalchemy import func, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.keys import NAMESPACE_EP
from cadre.logic.record import End, record_columns
from cadre.model import Tenure, record_table, tenure_record_table, tenure_table
from cadre.shapes.common import RecordRef


class Claim(NamedTuple):
    """What one record of a tenure says its ends are."""

    ref: RecordRef
    ends: "NamedEnds"


class NamedEnds(NamedTuple):
    """The records a tenure, or one of its records, names as its ends."""

    person: RecordRef
    position: RecordRef

    @classmethod
    def of(cls, row: Any) -> Self:
        """Read the ends from a row of either table that holds them."""
        return cls(
            RecordRef(namespace=row.person_namespace, key=row.person_key),
            RecordRef(namespace=row.position_namespace, key=row.position_key),
        )

    @property
    def columns(self) -> dict[str, str]:
        return {
            "person_namespace": self.person.namespace,
            "person_key": self.person.key,
            "position_namespace": self.position.namespace,
            "position_key": self.position.key,
        }


async def store_record_ends(
    conn: AsyncConnection, refs: Iterable[RecordRef], ends: NamedEnds
) -> None:
    """Set what the records say the ends of their tenure are."""
    table = tenure_record_table
    for ref in refs:
        stmt = insert(table).values(
            namespace=ref.namespace, key=ref.key, **ends.columns
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[table.c.resource, table.c.namespace, table.c.key],
            set_={**ends.columns, "written_at": func.clock_timestamp()},
        )
        await conn.execute(stmt)


async def store_written_ends(
    conn: AsyncConnection,
    tenure: Tenure,
    ref: RecordRef,
    attached: Collection[RecordRef],
    named: bool,
) -> None:
    """Keep the ends of a tenure for the records of the write that saved it.

    The record the write addresses says what the write `named`; a newly attached one
    says what the tenure does, since attaching it says they are one.
    """
    refs = dict.fromkeys(attached)
    if named:
        refs[ref] = None
    await store_record_ends(conn, refs, NamedEnds.of(tenure))


async def pick_ends(conn: AsyncConnection, tenure_ids: Sequence[int]) -> None:
    """Set the ends of tenures whose records moved to what their records say.

    The record written last wins, as the last write does. A tenure none of whose
    records say keeps its ends.
    """
    table = tenure_record_table
    for tenure_id in tenure_ids:
        records = record_columns(tenure_table.name).where(
            record_table.c.resource_id == tenure_id
        )
        stmt = (
            select(table)
            .where(tuple_(table.c.namespace, table.c.key).in_(records))
            .order_by(table.c.written_at.desc(), table.c.namespace, table.c.key)
            .limit(1)
        )
        row = (await conn.execute(stmt)).first()
        if row is None:
            continue
        ends = NamedEnds.of(row)
        await conn.execute(
            update(tenure_table)
            .where(tenure_table.c.id == tenure_id)
            .values(**ends.columns)
        )


async def claims_of(conn: AsyncConnection, tenure_id: int) -> list[Claim]:
    """List what the records of a tenure say its ends are, where they say.

    The `ep` record of a tenure folded into it says what its tombstone names.
    """
    table = tenure_record_table
    records = record_columns(tenure_table.name).where(
        record_table.c.resource_id == tenure_id
    )
    stmt = select(table).where(tuple_(table.c.namespace, table.c.key).in_(records))
    claims = {
        RecordRef(namespace=row.namespace, key=row.key): NamedEnds.of(row)
        for row in await conn.execute(stmt)
    }
    folded = select(tenure_table).where(tenure_table.c.merged_into_id == tenure_id)
    for row in await conn.execute(folded):
        ref = RecordRef(namespace=NAMESPACE_EP, key=str(row.id))
        claims.setdefault(ref, NamedEnds.of(row))
    return [Claim(ref, ends) for ref, ends in claims.items()]


async def tenures_naming(
    conn: AsyncConnection, end: End, refs: Collection[RecordRef]
) -> list[Tenure]:
    """List the live tenures of which any record, or one folded in, names the records.

    An end is the person or the position; the records are some of one resource's.
    """
    pairs = [(ref.namespace, ref.key) for ref in refs]
    said = tenure_record_table
    by_record = (
        select(record_table.c.resource_id)
        .join(
            said,
            (record_table.c.resource == said.c.resource)
            & (record_table.c.namespace == said.c.namespace)
            & (record_table.c.key == said.c.key),
        )
        .where(
            tuple_(said.c[end.namespace.name], said.c[end.key.name]).in_(pairs),
        )
    )
    by_tombstone = select(tenure_table.c.merged_into_id).where(
        tenure_table.c.merged_into_id.is_not(None),
        tuple_(end.namespace, end.key).in_(pairs),
    )
    stmt = (
        select(tenure_table)
        .where(
            tenure_table.c.merged_into_id.is_(None),
            tenure_table.c.id.in_(by_record.union(by_tombstone)),
        )
        .order_by(tenure_table.c.id)
    )
    return [Tenure(**row._mapping) for row in await conn.execute(stmt)]
