import pytest
from httpx2 import AsyncClient

from tests.conftest import ClientFactory


@pytest.mark.asyncio
async def test_patch_creates_updates_and_deletes(client: AsyncClient) -> None:
    created = await client.patch(
        "/api/1/persons/r/wikidata/Q61053", json={"label": "Olaf Scholz"}
    )
    assert created.status_code == 201, created.text
    person_id = created.json()["id"]
    germany = {"code": "de", "label": "Germany", "level": "national"}
    de = (await client.patch("/api/1/territories/r/rigour/de", json=germany)).json()
    citizen = {"label": "Scholz", "facts": {"citizenship": [{"value": "de"}]}}
    updated = await client.patch(f"/api/1/persons/r/ep/{person_id}", json=citizen)
    assert updated.status_code == 200
    assert updated.json()["country_ids"] == [de["id"]]
    by_key = (await client.get("/api/1/persons/r/wikidata/Q61053")).json()
    by_id = (await client.get(f"/api/1/persons/{person_id}")).json()
    assert by_key == by_id == updated.json()
    page = (await client.get("/api/1/persons")).json()
    listed = {k: v for k, v in by_id.items() if k != "facts"}
    assert page["total"] == 1 and page["results"] == [listed]

    deleted = await client.delete("/api/1/persons/r/wikidata/Q61053")
    assert deleted.status_code == 204
    assert (await client.delete(f"/api/1/persons/{person_id}")).status_code == 404


@pytest.mark.asyncio
async def test_only_admin_decides_removal_and_a_suppressed_person_takes_no_writes(
    client: AsyncClient, client_as: ClientFactory
) -> None:
    body = {"facts": {"name": [{"value": "Olaf Scholz"}]}}
    created = await client.patch("/api/1/persons/r/wikidata/Q61053", json=body)
    person_id = created.json()["id"]
    assert created.json()["status"] == "grace"
    assert (await client.get("/api/1/persons?status=grace")).json()["total"] == 1
    assert (await client.get("/api/1/persons?status=active")).json()["total"] == 0
    editor = await client_as("data-editor")
    for action in ("_restrict", "_suppress", "_release"):
        path = f"/api/1/persons/{person_id}/{action}"
        assert (await editor.post(path)).status_code == 403

    suppressed = await client.post(f"/api/1/persons/{person_id}/_suppress")
    assert suppressed.status_code == 200, suppressed.text
    detail = suppressed.json()
    assert (detail["status"], detail["label"], detail["facts"]) == (
        "suppressed",
        None,
        {},
    )
    refused = await client.patch("/api/1/persons/r/wikidata/Q61053", json=body)
    assert refused.status_code == 400

    released = await client.post(f"/api/1/persons/{person_id}/_release")
    assert released.json()["status"] == "grace"
    restricted = await client.post(f"/api/1/persons/{person_id}/_restrict")
    assert restricted.json()["status"] == "restricted"


@pytest.mark.asyncio
async def test_a_restricted_person_is_withheld_from_callers_who_cannot_decide(
    client: AsyncClient, client_as: ClientFactory
) -> None:
    body = {"facts": {"name": [{"value": "Olaf Scholz"}]}}
    created = await client.patch("/api/1/persons/r/wikidata/Q61053", json=body)
    person_id = created.json()["id"]
    await client.post(f"/api/1/persons/{person_id}/_restrict")
    viewer = await client_as("data-viewer")
    editor = await client_as("data-editor", "data-viewer")
    for caller, denied in ((viewer, 403), (editor, 403)):
        read = (await caller.get(f"/api/1/persons/{person_id}")).json()
        assert (read["status"], read["label"], read["facts"]) == (
            "restricted",
            None,
            {},
        )
        assert (await caller.get("/api/1/persons")).json()["total"] == 0
        facts = await caller.get("/api/1/persons/r/wikidata/Q61053/facts")
        exposure = await caller.get(f"/api/1/persons/{person_id}/exposure")
        assert (facts.status_code, exposure.status_code) == (denied, denied)
    query = {"names": ["Olaf Scholz"]}
    hits = await client.post("/api/1/persons/_reconcile", json=query)
    assert hits.json()["total"] == 0

    full = (await client.get(f"/api/1/persons/{person_id}")).json()
    assert full["label"] == "Olaf Scholz" and full["facts"]["name"]
    assert (await client.get("/api/1/persons")).json()["total"] == 1
    await client.post(f"/api/1/persons/{person_id}/_release")
    assert (await client.post("/api/1/persons/_reconcile", json=query)).json()[
        "total"
    ] == 1
