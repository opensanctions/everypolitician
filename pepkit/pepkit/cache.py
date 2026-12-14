"""Reuse source material across independent research jobs."""

import os
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import TracebackType
from typing import Any, Self

from sqlalchemy import (
    JSON,
    URL,
    BigInteger,
    Column,
    DateTime,
    MetaData,
    Table,
    Text,
    create_engine,
    make_url,
    select,
)
from sqlalchemy.dialects import postgresql, sqlite

metadata = MetaData()
wikidata_item = Table(
    "wikidata_item",
    metadata,
    # A redirect is looked up by the requested QID. The entity names its target.
    Column("qid", Text, primary_key=True),
    Column("revision", BigInteger, nullable=False),
    Column(
        "entity", JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False
    ),
    Column("fetched_at", DateTime(timezone=True), nullable=False),
)


def _database_url(url: str | URL | None) -> URL:
    if url is None:
        url = os.environ.get("PEPKIT_DATABASE_URL")
    if not url:
        home = Path.home() / ".pepkit"
        home.mkdir(parents=True, exist_ok=True)
        return URL.create("sqlite", database=str(home / "cache.db"))
    parsed = make_url(url)
    if parsed.drivername == "postgresql":
        return parsed.set(drivername="postgresql+psycopg")
    if parsed.drivername not in ("sqlite", "sqlite+pysqlite", "postgresql+psycopg"):
        raise ValueError("Use SQLite or PostgreSQL with psycopg for the pepkit cache")
    return parsed


class Cache:
    """Share expensive reads across runs without coupling jobs to a prior run."""

    def __init__(self, url: str | URL | None = None) -> None:
        self.engine = create_engine(_database_url(url))
        metadata.create_all(self.engine)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.engine.dispose()

    def get_items(
        self, qids: Iterable[str], max_age: timedelta = timedelta(days=7)
    ) -> dict[str, dict[str, Any]]:
        """Return fresh Wikidata items keyed by requested QID. Zero forces a refresh."""
        if max_age <= timedelta(0):
            return {}
        cols = wikidata_item.c
        query = select(cols.qid, cols.entity).where(
            cols.qid.in_(set(qids)), cols.fetched_at >= datetime.now(UTC) - max_age
        )
        with self.engine.connect() as conn:
            return {row.qid: row.entity for row in conn.execute(query)}

    def put_items(self, items: Mapping[str, dict[str, Any]]) -> None:
        """Store complete items so later requests can reuse any subset of a batch."""
        if not items:
            return
        now = datetime.now(UTC)
        rows = [
            {
                "qid": qid,
                "revision": entity["lastrevid"],
                "entity": entity,
                "fetched_at": now,
            }
            for qid, entity in items.items()
        ]
        insert = (
            sqlite.insert(wikidata_item)
            if self.engine.dialect.name == "sqlite"
            else postgresql.insert(wikidata_item)
        )
        upsert = insert.on_conflict_do_update(
            index_elements=[wikidata_item.c.qid],
            set_={
                "revision": insert.excluded.revision,
                "entity": insert.excluded.entity,
                "fetched_at": insert.excluded.fetched_at,
            },
        )
        with self.engine.begin() as conn:
            conn.execute(upsert, rows)
