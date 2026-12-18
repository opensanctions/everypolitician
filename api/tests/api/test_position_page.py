from typing import Any

import pytest
from httpx2 import AsyncClient

GERMANY: dict[str, Any] = {"code": "de", "label": "Germany", "level": "national"}
CHANCELLOR: dict[str, Any] = {
    "label": "Chancellor",
    "territory": {"namespace": "rigour", "key": "de"},
}


@pytest.mark.asyncio
async def test_pages_are_created_changed_by_id_and_queued(client: AsyncClient) -> None:
    await client.patch("/api/1/territories/r/rigour/de", json=GERMANY)
    position = await client.patch("/api/1/positions/r/wikidata/Q1", json=CHANCELLOR)
    by_key = "/api/1/positions/r/wikidata/Q1/pages"
    by_id = f"/api/1/positions/{position.json()['id']}/pages"
    created = await client.post(by_key, json={"url": "https://a.example"})
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "candidate"
    added = await client.post(
        by_id, json={"url": "https://b.example", "status": "broken"}
    )
    assert added.status_code == 201, added.text
    repeated = await client.post(by_id, json={"url": "https://a.example"})
    assert repeated.status_code == 409
    updated = await client.patch(
        f"{by_id}/{created.json()['id']}",
        json={"url": "https://c.example", "read_at": "2026-12-06T10:00:00Z"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "candidate"
    clash = await client.patch(
        f"{by_id}/{created.json()['id']}", json={"url": "https://b.example"}
    )
    assert clash.status_code == 409
    missing = await client.patch(f"{by_id}/999", json={"method": "x"})
    assert missing.status_code == 404

    for address in (position.json()["id"], "r/wikidata/Q1"):
        listed = await client.get(f"/api/1/positions/{address}/pages")
        assert [p["url"] for p in listed.json()] == [
            "https://c.example",
            "https://b.example",
        ]
    queue = await client.get(
        "/api/1/position-pages", params={"status": ["candidate", "rejected"]}
    )
    assert queue.json()["total"] == 1
    assert queue.json()["results"] == [updated.json()]
