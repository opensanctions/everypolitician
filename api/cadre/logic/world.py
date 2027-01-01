"""The world version, and the cache of predicate answers it keys.

The policy side of the model, territories, regimes, rules, types and the links between
them, changes rarely and is read on every exposure question. A `world` row holds a
version that every policy write bumps in its own transaction; `cached_by_world`
memoises a predicate's answers per (version, arguments), so a policy write anywhere
invalidates every answer and an instance write invalidates none. Answers are cached,
never table contents: memory follows what was asked, and a territory import, the most
frequent policy write, throws answers away rather than reloading tens of thousands of
rows. A check inside a policy write stays uncached: it runs before the write's bump,
so a cached answer would be the old world's.
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from functools import wraps
from typing import Any, Concatenate

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.model import world_table

WORLD_ID = 1
# Where a connection keeps the version `hold_world` read for it.
HELD = "cadre_world_version"
# Every cache the decorator made, so that `forget_world` can clear them.
CACHES: list[dict[tuple[Any, ...], Any]] = []


async def read_version(conn: AsyncConnection) -> int:
    """Return the world version, 0 when the row is missing."""
    stmt = select(world_table.c.version).where(world_table.c.id == WORLD_ID)
    return (await conn.execute(stmt)).scalar_one_or_none() or 0


async def bump_world(conn: AsyncConnection) -> None:
    """Move the world version on, in the transaction of a policy write.

    The version and the data become visible in one commit, so no reader caches an
    answer under a version whose data it cannot yet see. The row lock is the price:
    policy writes queue on it until the one holding it commits, and a bump left
    uncommitted on one connection blocks a policy write on another.
    """
    stmt = pg_insert(world_table).values(id=WORLD_ID, version=1)
    stmt = stmt.on_conflict_do_update(
        index_elements=[world_table.c.id],
        set_={"version": world_table.c.version + 1},
    )
    await conn.execute(stmt)


@asynccontextmanager
async def hold_world(conn: AsyncConnection) -> AsyncIterator[None]:
    """Answer every cached predicate on this connection from one read of the version.

    For a batch that asks many: each would otherwise be a round trip, which costs far
    more than a cached answer. A policy write that commits meanwhile may go unseen until
    the block ends, so never hold the world around a policy write.
    """
    info = conn.info
    if HELD in info:
        yield
        return
    info[HELD] = await read_version(conn)
    try:
        yield
    finally:
        del info[HELD]


def cached_by_world[**P, R](
    fn: Callable[Concatenate[AsyncConnection, P], Awaitable[R]],
) -> Callable[Concatenate[AsyncConnection, P], Awaitable[R]]:
    """Memoise a predicate's answers until the next policy write.

    For predicates over the policy side that exposure asks many times with the same
    arguments. The connection is left out of the key and only reads the version, so
    answers are shared across requests and connections. Positional, hashable
    arguments only. Not for checks inside a policy write: they run before the
    write's bump and would read the previous generation.
    """
    answers: dict[tuple[Any, ...], R] = {}
    CACHES.append(answers)
    generation = -1

    @wraps(fn)
    async def wrapper(conn: AsyncConnection, /, *args: P.args, **kwargs: P.kwargs) -> R:
        nonlocal generation
        if kwargs:
            raise TypeError("A cached predicate takes positional arguments only")
        held: int | None = conn.info.get(HELD)
        version = await read_version(conn) if held is None else held
        if version != generation:
            answers.clear()
            generation = version
        if args in answers:
            return answers[args]
        answer = await fn(conn, *args, **kwargs)
        # A policy write may have committed while the predicate ran, and another
        # call moved the generation on; the answer could predate the write.
        if generation == version:
            answers[args] = answer
        return answer

    return wrapper


def forget_world() -> None:
    """Drop every cached answer; for tests, whose truncates restart the version."""
    for answers in CACHES:
        answers.clear()
