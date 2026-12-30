from typing import Any

import pytest
from httpx2 import AsyncClient

from cadre.model import Account

GERMANY: dict[str, Any] = {"code": "de", "label": "Germany", "level": "national"}
NAMES: dict[str, Any] = {"name": [{"value": "Germany", "rank": "research"}]}
PATH = "/api/1/territories/r/rigour/de"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_single_reads_and_writes_embed_facts_and_lists_do_not(
    client: AsyncClient, account: Account, token: str
) -> None:
    written = await client.patch(
        PATH, json={**GERMANY, "facts": NAMES}, headers=bearer(token)
    )
    assert written.status_code == 201, written.text
    (fact,) = written.json()["facts"]["name"]
    assert fact["value"] == "Germany" and fact["rank"] == "research"
    assert fact["author"] == account.id
    assert (fact["namespace"], fact["key"]) == ("rigour", "de")

    by_id = await client.get(f"/api/1/territories/{written.json()['id']}")
    by_key = await client.get(PATH)
    assert by_id.json() == by_key.json() == written.json()
    listed = (await client.get("/api/1/territories")).json()["results"]
    assert "facts" not in listed[0]

    unknown = await client.patch(
        PATH, json={"facts": {"birthDate": [{"value": "2000"}]}}, headers=bearer(token)
    )
    assert unknown.status_code == 400
    assert unknown.json()["errors"][0]["loc"] == ["body", "facts", "birthDate"]


@pytest.mark.asyncio
async def test_retiring_answers_no_content_and_lists_show_retired_facts(
    client: AsyncClient, token: str
) -> None:
    facts = {"alias": [{"value": "BRD"}, {"value": "Bund"}, {"value": "DE"}]}
    written = await client.patch(
        PATH, json={**GERMANY, "facts": facts}, headers=bearer(token)
    )
    brd, bund, _ = [f["id"] for f in written.json()["facts"]["alias"]]
    auth = bearer(token)

    for _ in range(2):
        retired = await client.delete(f"/api/1/facts/{brd}", headers=auth)
        assert retired.status_code == 204
    assert (await client.delete("/api/1/facts/999", headers=auth)).status_code == 404
    batch = await client.post(
        "/api/1/facts/_delete", json={"ids": [bund, 999]}, headers=auth
    )
    assert batch.status_code == 404
    assert batch.json()["errors"][0]["loc"] == ["body", "ids", 1]
    batch = await client.post(
        "/api/1/facts/_delete", json={"ids": [bund]}, headers=auth
    )
    assert batch.status_code == 204
    assert (await client.delete(f"{PATH}/facts", headers=auth)).status_code == 204

    assert (await client.get(f"{PATH}/facts")).json() == {}
    listed = await client.get(f"{PATH}/facts", params={"include_deleted": True})
    aliases = listed.json()["alias"]
    assert len(aliases) == 3 and all(f["deleted_at"] for f in aliases)
    assert (await client.get(PATH)).json()["facts"] == {}


@pytest.mark.asyncio
async def test_languages_are_listed_by_label(client: AsyncClient) -> None:
    languages = (await client.get("/api/1/facts/_languages")).json()
    assert {"code": "deu", "label": "German"} in languages
    labels = [lang["label"] for lang in languages]
    assert labels == sorted(labels)


@pytest.mark.asyncio
async def test_properties_are_listed_per_resource_by_name(client: AsyncClient) -> None:
    url = "/api/1/facts/_properties"
    properties = (await client.get(url, params={"resource": "position"})).json()
    assert {
        "name": "wikidataId",
        "label": "Wikidata ID",
        "type": "identifier",
        "format": "wikidata",
    } in properties
    names = [prop["name"] for prop in properties]
    assert names == sorted(names) and "country" not in names
    params = {"resource": "position", "derived": "true"}
    shown = (await client.get(url, params=params)).json()
    assert {
        "name": "country",
        "label": "Country",
        "type": "country",
        "format": None,
    } in shown
    unknown = await client.get(url, params={"resource": "regime"})
    assert unknown.status_code == 400
