"""Reprocessing: bring derived state up to date with the clock and with merges.

A write derives its columns from the data and the date as they stand then, and folds
only the tenure it writes; the tasks here catch up with what has moved since, with
the duplicate tenures a person or position merge leaves behind, and with columns
added after the data was written. `cadre reprocess` runs them, each called by name.
The sweeps read every live row of their resource on every run, which a batch command
can afford, and commit per batch, so that API writes to the rows they update wait for
one batch rather than the whole run. No step needs the others committed atomically: a
run cut short leaves each row as consistent as a concurrent write would, and the next
run catches up.
"""

from collections.abc import Callable
from datetime import datetime
from time import monotonic

from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.body import refresh_body_statuses
from cadre.logic.person import repick_persons
from cadre.logic.position import refresh_position_facts, refresh_position_statuses
from cadre.logic.reconcile.sweep import count_words, reindex_stale
from cadre.logic.removal import refresh_person_statuses
from cadre.logic.tenure.write import fold_duplicate_tenures, refresh_tenures
from cadre.logs import get_logger

log = get_logger(__name__)


def stopwatch() -> Callable[[], float]:
    """Return a function that gives the seconds since it was last called."""
    at = monotonic()

    def lap() -> float:
        nonlocal at
        before, at = at, monotonic()
        return round(at - before, 1)

    return lap


async def reprocess(conn: AsyncConnection, now: datetime) -> None:
    """Run every reprocessing task, as of `now`.

    Persons, bodies and positions come first, so the tenure sweep reads their death
    and dissolution dates; folding before the tenure sweep, so it sees the merged
    tenures; person statuses after tenures and positions, since exposure reads
    both; the index last, so it sees all.
    """
    lap = stopwatch()
    await repick_persons(conn)
    log.info("Repicked persons", seconds=lap())
    bodies = await refresh_body_statuses(conn, now)
    log.info("Refreshed body statuses", changed=bodies, seconds=lap())
    positions = await refresh_position_statuses(conn, now)
    log.info("Refreshed position statuses", changed=positions, seconds=lap())
    folded = await fold_duplicate_tenures(conn)
    log.info("Folded duplicate tenures", folded=folded, seconds=lap())
    changed = await refresh_tenures(conn, now)
    log.info("Refreshed tenures", changed=changed, seconds=lap())
    derived = await refresh_position_facts(conn)
    log.info("Refreshed derived position facts", changed=derived, seconds=lap())
    statuses, slimmed = await refresh_person_statuses(conn, now.date())
    log.info(
        "Refreshed person statuses", changed=statuses, slimmed=slimmed, seconds=lap()
    )
    indexed = await reindex_stale(conn)
    log.info("Refreshed stale reconcile rows", indexed=indexed, seconds=lap())
    await count_words(conn)
    log.info("Counted the words of the indexes", seconds=lap())
