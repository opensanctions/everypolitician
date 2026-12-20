import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, make_url, update
from sqlalchemy.schema import CreateSchema, DropSchema

from pepkit import Cache
from pepkit.cache import MAX_AGE, wikidata_item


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
                .values(fetched_at=datetime.now(UTC) - MAX_AGE - timedelta(days=1))
            )

    with Cache() as cache:
        assert cache.get_items(["Q1", "Q2", "Q3"]) == {"Q2": other}
        assert cache.get_items(["Q1"], MAX_AGE + timedelta(days=2)) == {"Q1": first}
        assert cache.get_items(["Q2"], timedelta(0)) == {}

        updated = {**first, "lastrevid": 2_500_000_001, "claims": {"P31": []}}
        cache.put_items({"Q1": updated, "Q3": other})
        assert cache.get_items(["Q1", "Q2", "Q3"]) == {
            "Q1": updated,
            "Q2": other,
            "Q3": other,
        }


def test_read_any_number_of_items(database: None) -> None:
    items = {f"Q{n}": {"id": f"Q{n}", "lastrevid": 1} for n in range(1, 70_001)}
    with Cache() as cache:
        cache.put_items(items)
        assert cache.get_items(items) == items


def test_sparql_reuse(database: None, monkeypatch: pytest.MonkeyPatch) -> None:
    from httpx2 import Client, MockTransport, Request, Response

    from pepkit.wikidata import SparqlClient

    seen: list[str] = []
    monkeypatch.setattr("pepkit.requests.time.sleep", lambda delay: None)

    def serve(request: Request) -> Response:
        seen.append(str(request.url))
        if len(seen) == 1:
            return Response(200, text="upstream timeout")
        return Response(
            200,
            json={
                "results": {
                    "bindings": [
                        {
                            "item": {
                                "type": "uri",
                                "value": "http://www.wikidata.org/entity/Q64",
                            },
                            "name": {
                                "type": "literal",
                                "xml:lang": "de",
                                "value": "Berlin",
                            },
                        }
                    ]
                }
            },
        )

    with Client(transport=MockTransport(serve)) as http, Cache() as cache:
        service = SparqlClient(cache, http)
        assert service.instances("Q1221156", "Q183") == {"Q64"}
        assert service.instances("Q1221156", "Q183") == {"Q64"}
        assert len(seen) == 2
        service.instances("Q1221156", "Q183", timedelta(0))
        assert len(seen) == 3
        other = SparqlClient(cache, http, "https://other.invalid/")
        other.instances("Q1221156", "Q183")
        assert len(seen) == 4
        row = service.select("SELECT ?name WHERE {}")[0]
        assert row["name"].lang == "de" and row["name"].value == "Berlin"


def test_shared_pacing(database: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pepkit.cache.time.time", lambda: 1000.0)
    with Cache() as a, Cache() as b:
        assert a.reserve("wd", 0.5) == 0
        assert b.reserve("wd", 0.5) == 0.5
        assert b.reserve("sparql", 1) == 0
        a.defer("wd", 10)
        assert b.reserve("wd", 0.5) == 10
        assert a.reserve("wd", 0.5) == 10.5
        assert a.reserve("sparql", 1) == 1


def test_concurrent_slots(database: None) -> None:
    from concurrent.futures import ThreadPoolExecutor

    with Cache() as cache, ThreadPoolExecutor(max_workers=4) as pool:
        delays = sorted(pool.map(lambda _: cache.reserve("worker", 30), range(4)))
        assert delays == pytest.approx([0, 30, 60, 90], abs=3)


def test_split_over_budget_query(monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import timedelta

    from httpx2 import Client, MockTransport, Request, Response

    from pepkit.wikidata import SparqlClient

    monkeypatch.setattr("pepkit.requests.time.sleep", lambda delay: None)

    def serve(request: Request) -> Response:
        q = request.url.params["query"]
        if " " in q:
            return Response(504)
        return Response(
            200,
            json={"results": {"bindings": [{"x": {"type": "literal", "value": q}}]}},
        )

    with Cache("sqlite://") as cache, Client(transport=MockTransport(serve)) as http:
        service = SparqlClient(cache, http)
        rows = service.batches(["Q2", "Q1"], str, timedelta(days=1))
        assert [row["x"].value for row in rows] == ["wd:Q1", "wd:Q2"]
        assert (
            cache.get_query(service.endpoint, "wd:Q1 wd:Q2", timedelta(days=1)) is None
        )


def test_long_cooldown_does_not_extend_on_retry(
    database: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from httpx2 import Client, MockTransport, Request, Response

    from pepkit.cache import RateLimited
    from pepkit.wikidata import QLEVER, SparqlClient

    now = 1000.0
    monkeypatch.setattr("pepkit.cache.time.time", lambda: now)
    calls = 0

    def serve(request: Request) -> Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return Response(429, headers={"Retry-After": "1500"})
        return Response(200, json={"results": {"bindings": []}})

    with Cache() as a, Cache() as b, Client(transport=MockTransport(serve)) as http:
        for cache in [a, b, a]:
            with pytest.raises(RateLimited, match="1500s"):
                SparqlClient(cache, http, QLEVER).select("SELECT * WHERE {}")
        assert calls == 1
        assert b.reserve("www.wikidata.org", 0.5) == 0
        now += 1500
        assert SparqlClient(b, http, QLEVER).select("SELECT * WHERE {}") == []
        assert calls == 2


def test_paced_transport_replays_rate_limited_patch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from httpx2 import Client, MockTransport, Request, Response

    from pepkit.requests import PacedTransport

    now = 1000.0
    calls: list[tuple[float, bytes]] = []

    def advance(delay: float) -> None:
        nonlocal now
        now += delay

    def serve(request: Request) -> Response:
        calls.append((now, request.content))
        if len(calls) == 1:
            return Response(429, headers={"Retry-After": "45"})
        return Response(201)

    monkeypatch.setattr("pepkit.cache.time.time", lambda: now)
    monkeypatch.setattr("pepkit.requests.time.sleep", advance)
    with (
        Cache("sqlite://") as cache,
        Client(transport=PacedTransport(cache, 0.2, MockTransport(serve))) as http,
    ):
        assert http.patch("https://example.org", content=b"test").status_code == 201
        assert calls == [(1000.0, b"test"), (1045.0, b"test")]


def test_cooldown_after_reservation(
    database: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = 1000.0
    monkeypatch.setattr("pepkit.cache.time.time", lambda: now)
    with Cache() as worker, Cache() as other:

        def sleep(delay: float) -> None:
            nonlocal now
            now += delay
            if now == 1001.0:
                other.defer("example.org", 45)

        monkeypatch.setattr("pepkit.cache.time.sleep", sleep)
        assert other.reserve("example.org", 1) == 0
        worker.wait("example.org", 1)
        assert now == 1046.0
        assert other.reserve("example.org", 1) == 1
