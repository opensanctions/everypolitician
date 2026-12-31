"""What each record of a tenure says its ends are, and picking the tenure's from it."""

from collections.abc import Collection, Iterable, Sequence
from typing import Any, NamedTuple, Self

from sqlalchemy import func, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.record import record_columns
from cadre.model import Tenure, record_table, tenure_record_table, tenure_table
from cadre.shapes.common import RecordRef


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
