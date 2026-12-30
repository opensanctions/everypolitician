"""A body's legislative calendar and the months eligible for tenure inference."""

from collections.abc import Sequence
from itertools import combinations

from rigour.dates import DateInterval, prefix_interval
from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, InvalidWrite, Merged, NotFound
from cadre.logic.dates import compatible
from cadre.logic.operation import Operation
from cadre.logic.record import mark_changed
from cadre.model import (
    Term,
    body_table,
    position_table,
    position_type_table,
    term_table,
)
from cadre.shapes.term import TermWrite


async def lock_bodies(conn: AsyncConnection, ids: Sequence[int]) -> None:
    """Serialize edits and merges even when a body has no terms to lock yet."""
    stmt = (
        select(body_table.c.id, body_table.c.merged_into_id)
        .where(body_table.c.id.in_(ids))
        .order_by(body_table.c.id)
        .with_for_update()
    )
    rows = (await conn.execute(stmt)).all()
    for row in rows:
        if row.merged_into_id is not None:
            raise Merged(body_table.name, row.merged_into_id)
    if len(rows) != len(ids):
        raise NotFound("No such body")


async def list_terms(conn: AsyncConnection, ids: Sequence[int]) -> list[Term]:
    stmt = (
        select(term_table)
        .where(term_table.c.body_id.in_(ids))
        .order_by(term_table.c.start_date.desc())
    )
    return [Term(**row._mapping) for row in await conn.execute(stmt)]


def term_name(term: Term) -> str:
    """Name a term for an editor, who never sees its id."""
    period = f"{term.start_date} – {term.end_date}"
    return f"{term.label} ({period})" if term.label else period


def conflicting_starts(a: str, b: str) -> bool:
    """A year-only start reserves the entire year, though it cannot date a tenure."""
    return compatible(a[:7], b[:7])


async def check_calendar_merge(conn: AsyncConnection, ids: Sequence[int]) -> None:
    """Only exact duplicates may be dropped when moving terms to the survivor."""
    await lock_bodies(conn, ids)
    for a, b in combinations(await list_terms(conn, ids), 2):
        if a.body_id == b.body_id or not conflicting_starts(a.start_date, b.start_date):
            continue
        if (a.start_date, a.end_date, a.label, a.source_url) != (
            b.start_date,
            b.end_date,
            b.label,
            b.source_url,
        ):
            raise Conflict(f"Terms {term_name(a)} and {term_name(b)} conflict")


def term_date(field: str, value: str) -> DateInterval:
    """Limit prefix dates to day precision, excluding timestamps."""
    try:
        if len(value) not in (4, 7, 10):
            raise ValueError
        return prefix_interval(value)
    except (ValueError, OverflowError) as exc:
        raise InvalidWrite(
            "Expected YYYY, YYYY-MM or YYYY-MM-DD", loc=("body", field)
        ) from exc


async def add_term(
    conn: AsyncConnection, body_id: int, data: TermWrite, op: Operation
) -> Term:
    start = term_date("start_date", data.start_date)
    end = term_date("end_date", data.end_date)
    if start.start >= end.end:
        raise InvalidWrite("Term ends before it starts", loc=("body", "end_date"))
    await lock_bodies(conn, [body_id])
    for term in await list_terms(conn, [body_id]):
        if conflicting_starts(data.start_date, term.start_date):
            raise Conflict(
                f"Start date conflicts with {term_name(term)}",
                loc=("body", "start_date"),
            )
    stmt = (
        insert(term_table)
        .values(body_id=body_id, **data.given(creating=True))
        .returning(term_table)
    )
    row = (await conn.execute(stmt)).one()
    await mark_changed(conn, body_table, [body_id])
    op.touch(body_table.name, body_id)
    return Term(**row._mapping)


async def delete_term(
    conn: AsyncConnection, body_id: int, term_id: int, op: Operation
) -> None:
    await lock_bodies(conn, [body_id])
    stmt = (
        delete(term_table)
        .where(term_table.c.body_id == body_id, term_table.c.id == term_id)
        .returning(term_table.c.id)
    )
    if await conn.scalar(stmt) is None:
        raise NotFound(f"No term {term_id} on body {body_id}")
    await mark_changed(conn, body_table, [body_id])
    op.touch(body_table.name, body_id)


async def position_calendars(
    conn: AsyncConnection, ids: Sequence[int]
) -> dict[int, dict[str, str]]:
    """Map legislative position ids to term ends by start month in one batch."""
    stmt = (
        select(position_table.c.id, term_table.c.start_date, term_table.c.end_date)
        .select_from(position_table)
        .join(
            position_type_table,
            position_table.c.position_type_code == position_type_table.c.code,
        )
        .join(term_table, position_table.c.body_id == term_table.c.body_id)
        .where(
            position_table.c.id.in_(ids),
            position_type_table.c.body_type_code == "legislature",
        )
    )
    calendars: dict[int, dict[str, str]] = {}
    for row in await conn.execute(stmt):
        if len(row.start_date) >= 7:
            calendars.setdefault(row.id, {})[row.start_date[:7]] = row.end_date
    return calendars
