from typing import Any

import pytest
from httpx2 import AsyncClient

from cadre.model import AccountKind
from tests.api.test_errors import assert_error_shape
from tests.conftest import ClientFactory

PERSONS = "/api/1/persons"


async def merged_person(client: AsyncClient) -> int:
    for key in ("Q1", "Q2"):
        await client.patch(f"{PERSONS}/r/wikidata/{key}", json={"label": key})
    records = [{"namespace": "wikidata", "key": key} for key in ("Q1", "Q2")]
    merged = await client.post(f"{PERSONS}/_merge", json={"records": records})
    return int(merged.json()["id"])


def split_body(**fields: Any) -> dict[str, Any]:
    records = [{"namespace": "wikidata", "key": "Q2"}, {"namespace": "ep", "key": "2"}]
    return {"records": records, "label": "B", "audit": {"note": "Two people"}, **fields}


@pytest.mark.asyncio
async def test_split_answers_the_new_resource_and_logs_what_moved(
    client: AsyncClient,
) -> None:
    source = await merged_person(client)
    created = await client.post(f"{PERSONS}/{source}/_split", json=split_body())
    assert created.status_code == 201, created.text
    body = created.json()
    assert created.headers["location"] == f"{PERSONS}/{body['id']}"
    assert body["label"] == "B"
    assert {(r["namespace"], r["key"]) for r in body["records"]} == {
        ("ep", "2"),
        ("ep", str(body["id"])),
        ("wikidata", "Q2"),
    }
    assert (await client.get(created.headers["location"])).json() == body
    gone = await client.get(f"{PERSONS}/2")
    assert gone.headers["location"] == created.headers["location"]
    for person in (source, body["id"]):
        [event, *_] = (await client.get(f"{PERSONS}/{person}/history")).json()[
            "results"
        ]
        assert event["action"].endswith("/persons/{person_id}/_split")
        assert event["note"] == "Two people"
        assert {(m["resource"], m["key"], m["to_id"]) for m in event["moved"]} == {
            ("person", "2", body["id"]),
            ("person", "Q2", body["id"]),
        }


@pytest.mark.asyncio
async def test_split_refusals_name_the_record(client: AsyncClient) -> None:
    source = await merged_person(client)
    path = f"{PERSONS}/{source}/_split"
    assert_error_shape(
        await client.post(path, json=split_body(records=[])), 400, ["body", "records"]
    )
    assert (await client.post(path, json=split_body())).status_code == 201
    again = await client.post(path, json=split_body())
    assert_error_shape(again, 409, ["body", "records", 0])
    assert_error_shape(
        await client.post(f"{PERSONS}/2/_split", json=split_body()), 409, None
    )


@pytest.mark.asyncio
async def test_a_split_into_a_resource_answers_that_one_and_takes_no_fields_of_a_new(
    client: AsyncClient,
) -> None:
    source = await merged_person(client)
    path = f"{PERSONS}/{source}/_split"
    q2 = [{"namespace": "wikidata", "key": "Q2"}]
    other = (await client.post(path, json=split_body(records=q2))).json()["id"]
    body = {"records": [{"namespace": "ep", "key": "2"}], "into": other}
    refused = await client.post(path, json={**body, "label": "B"})
    assert_error_shape(refused, 400, ["body"])
    moved = await client.post(path, json=body)
    assert moved.status_code == 200, moved.text
    assert moved.headers["location"] == f"{PERSONS}/{other}"
    assert moved.json()["id"] == other
    assert {"namespace": "ep", "key": "2"}.items() <= moved.json()["records"][0].items()
    for person in (source, other):
        history = (await client.get(f"{PERSONS}/{person}/history")).json()["results"]
        assert [m["to_id"] for m in history[0]["moved"]] == [other]


@pytest.mark.asyncio
async def test_only_a_user_lifts_the_mark_a_job_may_set(
    client: AsyncClient, client_as: ClientFactory
) -> None:
    source = await merged_person(client)
    other = (await client.post(f"{PERSONS}/{source}/_split", json=split_body())).json()
    listed = await client.get(f"{PERSONS}/{source}/_distinct")
    assert listed.json() == [{"id": other["id"]}]
    mark = f"{PERSONS}/{source}/_distinct/{other['id']}"
    assert_error_shape(await client.delete(mark), 403, None)
    user = await client_as("admin", kind=AccountKind.user)
    lifted = await user.delete(mark, params={"note": "Same after all"})
    assert lifted.status_code == 204, lifted.text
    assert (await client.get(f"{PERSONS}/{source}/_distinct")).json() == []
    assert_error_shape(await user.delete(mark), 404, None)
    [event, *_] = (await client.get(f"{PERSONS}/{source}/history")).json()["results"]
    assert event["note"] == "Same after all"
    records = [{"namespace": "wikidata", "key": key} for key in ("Q1", "Q2")]
    merged = await client.post(f"{PERSONS}/_merge", json={"records": records})
    assert merged.json()["id"] == source


@pytest.mark.asyncio
async def test_a_job_marks_two_live_resources_distinct_without_a_split(
    client: AsyncClient,
) -> None:
    survivor = await merged_person(client)
    other = await client.patch(f"{PERSONS}/r/wikidata/Q3", json={"label": "Q3"})
    other_id = other.json()["id"]
    marks = f"{PERSONS}/{survivor}/_distinct"
    for loser, status in ((survivor, 400), (2, 409), (999, 404)):
        refused = await client.put(f"{marks}/{loser}")
        assert refused.status_code == status, refused.text
    marked = await client.put(f"{marks}/{other_id}", params={"note": "Namesakes"})
    assert marked.status_code == 204, marked.text
    assert (await client.get(marks)).json() == [{"id": other_id}]
    records = [{"namespace": "wikidata", "key": key} for key in ("Q1", "Q3")]
    merged = await client.post(f"{PERSONS}/_merge", json={"records": records})
    assert_error_shape(merged, 409, None)


@pytest.mark.asyncio
async def test_split_needs_the_write_permission(
    client: AsyncClient, client_as: ClientFactory
) -> None:
    source = await merged_person(client)
    viewer = await client_as("data-viewer")
    refused = await viewer.post(f"{PERSONS}/{source}/_split", json=split_body())
    assert_error_shape(refused, 403, None)
