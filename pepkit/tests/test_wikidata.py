from typing import Any

import pytest
from httpx2 import Client, MockTransport, Request, Response

from pepkit import Cache
from pepkit.wikidata import Claim, WikidataClient


def test_statement_evidence() -> None:
    def reference(*urls: str) -> dict[str, Any]:
        return {"snaks": {"P854": [{"datavalue": {"value": url}} for url in urls]}}

    claim = Claim(
        {
            "id": "Q100$38CEBA46-75CF-4B46-9472-09D0E22057B3",
            "qualifiers": {
                "P768": [
                    {"datavalue": {"value": {"id": "Q123"}}},
                    {"snaktype": "somevalue"},
                    {"datavalue": {"value": {"id": "Q456"}}},
                ]
            },
            "references": [
                {"snaks": {"P854": [{"snaktype": "novalue"}]}},
                reference("ftp://example.org/file", "example.org", "https://"),
                reference("https://bad host/", "https://example.org/first#term"),
                reference("http://example.org/second"),
            ],
        }
    )
    assert claim.statement_id == "Q100$38CEBA46-75CF-4B46-9472-09D0E22057B3"
    assert list(claim.qualifier_qids("P768")) == ["Q123", "Q456"]
    assert list(claim.qualifier_qids("P4100")) == []
    assert claim.reference_url == "https://example.org/first#term"
    assert Claim({}).statement_id is None
    assert Claim({}).reference_url is None


def test_overlapping_lookups_and_redirects(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    monkeypatch.setattr("pepkit.requests.time.sleep", lambda delay: None)

    def serve(request: Request) -> Response:
        keys = request.url.params["ids"]
        seen.append(keys)
        if len(seen) == 1:
            return Response(200, json={"error": {"code": "maxlag"}})
        if keys == "Q9":
            return Response(200, json={"entities": {}})
        entities: dict[str, Any] = {}
        for key in keys.split("|"):
            if key == "Q3":
                entities[key] = {"missing": ""}
            else:
                entities[key] = {
                    "id": "Q4" if key == "Q1" else key,
                    "lastrevid": len(seen),
                    "labels": {},
                    "aliases": {},
                    "claims": {},
                    "descriptions": {},
                    "sitelinks": {},
                }
        return Response(200, json={"entities": entities})

    with Cache("sqlite://") as cache, Client(transport=MockTransport(serve)) as http:
        wd = WikidataClient(cache, http)
        items = wd.fetch_items(["Q1", "Q2", "Q3", "Q1"])
        assert list(items) == ["Q1", "Q2"]
        assert items["Q1"].qid == "Q4"
        assert items["Q1"].requested == "Q1"
        assert wd.fetch_item("Q1") == items["Q1"]
        wd.fetch_items(["Q2", "Q5"])
        fresh = WikidataClient(cache, http, refresh=True).fetch_item("Q2")
        assert fresh != items["Q2"] and fresh == wd.fetch_item("Q2")
        assert seen == ["Q1|Q2|Q3", "Q1|Q2|Q3", "Q5", "Q2"]
        with pytest.raises(RuntimeError, match="Incomplete"):
            wd.fetch_item("Q9")
        assert not cache.get_items(["Q9"])


def test_refresh_pacing(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []
    calls = 0
    monkeypatch.setattr("pepkit.requests.time.sleep", waits.append)

    def serve(request: Request) -> Response:
        nonlocal calls
        calls += 1
        assert request.url.params["maxlag"] == "5"
        if calls == 1:
            return Response(429, headers={"Retry-After": "30"})
        if calls == 2:
            return Response(200, json={"error": {"code": "maxlag"}})
        return Response(
            200,
            json={
                "entities": {
                    "Q42": {
                        "id": "Q42",
                        "lastrevid": 42,
                        "labels": {},
                        "aliases": {},
                        "claims": {},
                        "descriptions": {},
                        "sitelinks": {},
                    }
                }
            },
        )

    with Cache("sqlite://") as cache, Client(transport=MockTransport(serve)) as http:
        wd = WikidataClient(cache, http, refresh=True)
        assert wd.fetch_item("Q42") == wd.fetch_item("Q42")
        assert calls == 3 and waits[0] == 30 and max(waits[1:]) >= 5
