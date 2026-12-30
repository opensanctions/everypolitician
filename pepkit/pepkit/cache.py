"""Reuse source material across independent research jobs."""

import os
import time
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from itertools import batched
from pathlib import Path
from types import TracebackType
from typing import Any, Self

from sqlalchemy import (
    JSON,
    URL,
    BigInteger,
    Column,
    DateTime,
    Float,
    MetaData,
    RowMapping,
    Table,
    Text,
    create_engine,
    delete,
    func,
    make_url,
    select,
)
from sqlalchemy.dialects import postgresql, sqlite

MAX_WAIT = 120
# How old a cached source read may be before it is fetched again.
MAX_AGE = timedelta(days=20)
CHUNK = 10_000


class RateLimited(RuntimeError):
    """The service has requested a long pause across the shared cache."""


metadata = MetaData()
pacer = Table(
    "request_pacer",
    metadata,
    Column("host", Text, primary_key=True),
    Column("next_at", Float, nullable=False),
)
sparql = Table(
    "sparql",
    metadata,
    Column("endpoint", Text, primary_key=True),
    Column("digest", Text, primary_key=True),
    Column("query", Text, nullable=False),
    Column(
        "result", JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False
    ),
    Column("fetched_at", DateTime(timezone=True), nullable=False),
)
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

wikipedia_article = Table(
    "wikipedia_article",
    metadata,
    Column("lang", Text, primary_key=True),
    # The title asked for. `landed` names the page it led to through any redirect.
    Column("title", Text, primary_key=True),
    Column("landed", Text, nullable=False),
    Column("page_id", BigInteger, nullable=False),
    Column("revision", BigInteger, nullable=False),
    Column("html", Text, nullable=False),
    Column("fetched_at", DateTime(timezone=True), nullable=False),
)
wikipedia_listing = Table(
    "wikipedia_listing",
    metadata,
    Column("lang", Text, primary_key=True),
    # A category, with its `Category:` prefix, or an article whose links are listed.
    Column("title", Text, primary_key=True),
    Column(
        "pages", JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False
    ),
    Column("fetched_at", DateTime(timezone=True), nullable=False),
)
llm_answer = Table(
    "llm_answer",
    metadata,
    # Covers all that shapes the answer, so a changed question never finds an old one.
    Column("digest", Text, primary_key=True),
    Column("task", Text, nullable=False),
    Column("model", Text, nullable=False),
    Column(
        "output", JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False
    ),
    Column(
        "usage", JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False
    ),
    Column("answered_at", DateTime(timezone=True), nullable=False),
)
llm_pending = Table(
    "llm_pending",
    metadata,
    # The same as in `llm_answer`, where the question moves once it is answered.
    Column("digest", Text, primary_key=True),
    Column("task", Text, nullable=False),
    Column("model", Text, nullable=False),
    # The provider's id, for looking a batch up. Resuming only needs the history.
    Column("batch", Text, nullable=False),
    Column(
        "history", JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False
    ),
    Column("submitted_at", DateTime(timezone=True), nullable=False),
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

    def _slot(self, host: str, interval: float, defer: float) -> float:
        # Atomic upsert serialises only reservations for the same host. Release
        # the connection before sleeping or issuing any network requests.
        pg = self.engine.dialect.name == "postgresql"
        insert = postgresql.insert if pg else sqlite.insert
        greatest = func.greatest if pg else func.max
        now = time.time()
        stmt = insert(pacer).values(host=host, next_at=now + defer + interval)
        reservation = stmt.on_conflict_do_update(
            index_elements=[pacer.c.host],
            set_={"next_at": greatest(pacer.c.next_at, now + defer) + interval},
        ).returning(pacer.c.next_at)
        with self.engine.begin() as conn:
            end = conn.execute(reservation).scalar_one()
            delay = max(0.0, float(end) - interval - time.time())
            # Roll back an unused slot so checking a cooldown cannot extend it.
            if interval and delay > MAX_WAIT:
                raise RateLimited(f"{host} deferred for {delay:.0f}s")
        return delay

    def reserve(self, host: str, interval: float) -> float:
        return self._slot(host, interval, 0)

    def defer(self, host: str, seconds: float) -> None:
        # Keep Retry-After separate from ordinary reservations. Workers
        # already asleep for a slot must also honour a new server pause.
        self._slot(f"retry:{host}", 0, seconds)
        self._slot(host, 0, seconds)

    def wait(self, host: str, interval: float) -> None:
        while (delay := self.reserve(host, interval)) > 0:
            due = time.time() + delay
            time.sleep(delay)
            query = select(pacer.c.next_at).where(pacer.c.host == f"retry:{host}")
            with self.engine.connect() as conn:
                until = conn.scalar(query)
            if until is None or until <= due:
                return

    def get_items(
        self, qids: Iterable[str], max_age: timedelta = MAX_AGE
    ) -> dict[str, dict[str, Any]]:
        """Return fresh Wikidata items keyed by requested QID. Zero forces a refresh."""
        if max_age <= timedelta(0):
            return {}
        cols = wikidata_item.c
        since = datetime.now(UTC) - max_age
        items: dict[str, dict[str, Any]] = {}
        # Chunked, as databases cap the parameters of one statement.
        with self.engine.connect() as conn:
            for chunk in batched(sorted(set(qids)), CHUNK):
                query = select(cols.qid, cols.entity).where(
                    cols.qid.in_(chunk), cols.fetched_at >= since
                )
                items.update({row.qid: row.entity for row in conn.execute(query)})
        return items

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

    def get_query(
        self, endpoint: str, query: str, max_age: timedelta
    ) -> dict[str, Any] | None:
        """Reuse SELECT results only within the caller's freshness window."""
        if max_age <= timedelta(0):
            return None
        cols = sparql.c
        stmt = select(cols.result).where(
            cols.endpoint == endpoint,
            cols.digest == sha256(query.encode()).hexdigest(),
            cols.fetched_at >= datetime.now(UTC) - max_age,
        )
        with self.engine.connect() as conn:
            result: dict[str, Any] | None = conn.scalar(stmt)
            return result

    def put_query(self, endpoint: str, query: str, result: dict[str, Any]) -> None:
        """Keep the original query alongside its response for inspection."""
        insert = (
            sqlite.insert(sparql)
            if self.engine.dialect.name == "sqlite"
            else postgresql.insert(sparql)
        )
        stmt = insert.on_conflict_do_update(
            index_elements=[sparql.c.endpoint, sparql.c.digest],
            set_={
                "result": insert.excluded.result,
                "fetched_at": insert.excluded.fetched_at,
            },
        )
        with self.engine.begin() as conn:
            conn.execute(
                stmt,
                {
                    "endpoint": endpoint,
                    "digest": sha256(query.encode()).hexdigest(),
                    "query": query,
                    "result": result,
                    "fetched_at": datetime.now(UTC),
                },
            )

    def _put(self, table: Table, row: Mapping[str, Any]) -> None:
        """Insert a row, or replace the one that holds its primary key."""
        pg = self.engine.dialect.name == "postgresql"
        insert = (postgresql.insert if pg else sqlite.insert)(table)
        keys = [c.name for c in table.primary_key]
        stmt = insert.on_conflict_do_update(
            index_elements=keys,
            set_={k: insert.excluded[k] for k in row if k not in keys},
        )
        with self.engine.begin() as conn:
            conn.execute(stmt, dict(row))

    def get_article(
        self, lang: str, title: str, max_age: timedelta
    ) -> RowMapping | None:
        """Return the stored `wikipedia_article` row unless it is older than `max_age`."""
        if max_age <= timedelta(0):
            return None
        cols = wikipedia_article.c
        stmt = select(wikipedia_article).where(
            cols.lang == lang,
            cols.title == title,
            cols.fetched_at >= datetime.now(UTC) - max_age,
        )
        with self.engine.connect() as conn:
            return conn.execute(stmt).mappings().first()

    def put_article(
        self,
        lang: str,
        title: str,
        *,
        landed: str,
        page_id: int,
        revision: int,
        html: str,
    ) -> None:
        """Store an article under the title it was asked for."""
        self._put(
            wikipedia_article,
            {
                "lang": lang,
                "title": title,
                "landed": landed,
                "page_id": page_id,
                "revision": revision,
                "html": html,
                "fetched_at": datetime.now(UTC),
            },
        )

    def get_listing(
        self, lang: str, title: str, max_age: timedelta
    ) -> list[dict[str, Any]] | None:
        """Return the pages a category or list named, unless older than `max_age`."""
        if max_age <= timedelta(0):
            return None
        cols = wikipedia_listing.c
        stmt = select(cols.pages).where(
            cols.lang == lang,
            cols.title == title,
            cols.fetched_at >= datetime.now(UTC) - max_age,
        )
        with self.engine.connect() as conn:
            pages: list[dict[str, Any]] | None = conn.scalar(stmt)
            return pages

    def put_listing(self, lang: str, title: str, pages: list[dict[str, Any]]) -> None:
        """Store the pages a category or list names."""
        self._put(
            wikipedia_listing,
            {
                "lang": lang,
                "title": title,
                "pages": pages,
                "fetched_at": datetime.now(UTC),
            },
        )

    def get_answers(
        self, digests: Iterable[str], max_age: timedelta | None = None
    ) -> dict[str, RowMapping]:
        """Return the stored `llm_answer` rows by digest, of any age unless given one."""
        answers: dict[str, RowMapping] = {}
        with self.engine.connect() as conn:
            for chunk in batched(sorted(set(digests)), CHUNK):
                stmt = select(llm_answer).where(llm_answer.c.digest.in_(chunk))
                if max_age is not None:
                    since = datetime.now(UTC) - max_age
                    stmt = stmt.where(llm_answer.c.answered_at >= since)
                for row in conn.execute(stmt).mappings():
                    answers[row["digest"]] = row
        return answers

    def put_answer(
        self, digest: str, *, task: str, model: str, output: Any, usage: dict[str, int]
    ) -> None:
        """Store a model's answer with the tokens it cost."""
        self._put(
            llm_answer,
            {
                "digest": digest,
                "task": task,
                "model": model,
                "output": output,
                "usage": usage,
                "answered_at": datetime.now(UTC),
            },
        )

    def get_pending(self, digests: Iterable[str]) -> dict[str, RowMapping]:
        """Return the `llm_pending` rows of the questions that wait in a batch."""
        pending: dict[str, RowMapping] = {}
        with self.engine.connect() as conn:
            for chunk in batched(sorted(set(digests)), CHUNK):
                stmt = select(llm_pending).where(llm_pending.c.digest.in_(chunk))
                for row in conn.execute(stmt).mappings():
                    pending[row["digest"]] = row
        return pending

    def put_pending(
        self, digest: str, *, task: str, model: str, batch: str, history: Any
    ) -> None:
        """Store which batch will answer a question, and what is needed to resume it."""
        self._put(
            llm_pending,
            {
                "digest": digest,
                "task": task,
                "model": model,
                "batch": batch,
                "history": history,
                "submitted_at": datetime.now(UTC),
            },
        )

    def drop_pending(self, digest: str) -> None:
        """Forget a question's batch, once it is answered or can't be any more."""
        with self.engine.begin() as conn:
            conn.execute(delete(llm_pending).where(llm_pending.c.digest == digest))
