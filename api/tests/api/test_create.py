from typing import Any

import pytest
from httpx2 import AsyncClient

from cadre.model import AccountKind
from tests.conftest import ClientFactory

GERMANY: dict[str, Any] = {"code": "de", "label": "Germany", "level": "national"}
DE = {"namespace": "rigour", "key": "de"}


def named(name: str, **fields: Any) -> dict[str, Any]:
    return {"facts": {"name": [{"value": name}]}, **fields}


async def user(client: AsyncClient, client_as: ClientFactory) -> AsyncClient:
    await client.patch("/api/1/territories/r/rigour/de", json=GERMANY)
    return await client_as("admin", kind=AccountKind.user)


@pytest.mark.parametrize(
    ("resource", "body"),
    [
        ("persons", named("Olaf Scholz")),
        ("positions", named("Chancellor", territory=DE)),
        ("bodies", named("Bundestag", territory=DE)),
        ("territories", named("Bavaria", level="regional", parent=DE)),
    ],
)
@pytest.mark.asyncio
async def test_post_creates_with_only_the_ep_record(
    client: AsyncClient,
    client_as: ClientFactory,
    resource: str,
    body: dict[str, Any],
) -> None:
    caller = await user(client, client_as)
    created = await caller.post(f"/api/1/{resource}", json=body)
    assert created.status_code == 201, created.text
    read = created.json()
    own = {"namespace": "ep", "key": str(read["id"])}
    assert [
        {"namespace": r["namespace"], "key": r["key"]} for r in read["records"]
    ] == [own]
    assert read["label"] == body["facts"]["name"][0]["value"]
    [fact] = read["facts"]["name"]
    assert {"namespace": fact["namespace"], "key": fact["key"]} == own


@pytest.mark.asyncio
async def test_post_refuses_same_as(
    client: AsyncClient, client_as: ClientFactory
) -> None:
    caller = await user(client, client_as)
    body = named("Olaf Scholz", same_as=[{"namespace": "wikidata", "key": "Q61053"}])
    refused = await caller.post("/api/1/persons", json=body)
    assert refused.status_code == 400, refused.text
    assert (await caller.get("/api/1/persons")).json()["total"] == 0


@pytest.mark.asyncio
async def test_a_tenure_post_answers_the_tenure_it_folds_into(
    client: AsyncClient, client_as: ClientFactory
) -> None:
    caller = await user(client, client_as)
    person = (await caller.post("/api/1/persons", json=named("Olaf Scholz"))).json()
    position = (
        await caller.post("/api/1/positions", json=named("Chancellor", territory=DE))
    ).json()
    ends = {
        "person": {"namespace": "ep", "key": str(person["id"])},
        "position": {"namespace": "ep", "key": str(position["id"])},
        "facts": {"startDate": [{"value": "2021-12-08"}]},
    }
    created = await caller.post("/api/1/tenures", json=ends)
    assert created.status_code == 201, created.text
    again = await caller.post("/api/1/tenures", json=ends)
    assert again.status_code == 200, again.text
    assert again.json()["id"] == created.json()["id"]
