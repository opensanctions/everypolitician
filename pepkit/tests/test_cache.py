import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, make_url, update
from sqlalchemy.schema import CreateSchema, DropSchema

from pepkit import Cache
from pepkit.cache import wikidata_item


@pytest.fixture(params=["sqlite", "postgresql"])
def database(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    if request.param == "sqlite":
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.delenv("PEPKIT_DATABASE_URL", raising=False)
        yield
        return

    dsn = os.environ.get("PEPKIT_TEST_POSTGRES_URL")
    if not dsn:
        pytest.skip("Set PEPKIT_TEST_POSTGRES_URL to exercise PostgreSQL")
    url = make_url(dsn).set(drivername="postgresql+psycopg")
    schema = f"pepkit_test_{uuid4().hex}"
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
    try:
        isolated = url.update_query_dict({"options": f"-csearch_path={schema}"})
        monkeypatch.setenv(
            "PEPKIT_DATABASE_URL", isolated.render_as_string(hide_password=False)
        )
        yield
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        engine.dispose()


def test_reuse_items_across_jobs(database: None) -> None:
    first = {"id": "Q1", "lastrevid": 2_500_000_000, "labels": {"de": {"value": "Ä"}}}
    other = {"id": "Q2", "lastrevid": 17, "claims": {}}
    with Cache() as cache:
        cache.put_items({"Q1": first, "Q2": other})
        # The second job asks for an overlapping batch after Q1 has aged out.
        with cache.engine.begin() as conn:
            conn.execute(
                update(wikidata_item)
                .where(wikidata_item.c.qid == "Q1")
                .values(fetched_at=datetime.now(UTC) - timedelta(days=8))
            )

    with Cache() as cache:
        assert cache.get_items(["Q1", "Q2", "Q3"]) == {"Q2": other}
        assert cache.get_items(["Q1"], timedelta(days=10)) == {"Q1": first}
        assert cache.get_items(["Q2"], timedelta(0)) == {}

        updated = {**first, "lastrevid": 2_500_000_001, "claims": {"P31": []}}
        cache.put_items({"Q1": updated, "Q3": other})
        assert cache.get_items(["Q1", "Q2", "Q3"]) == {
            "Q1": updated,
            "Q2": other,
            "Q3": other,
        }
