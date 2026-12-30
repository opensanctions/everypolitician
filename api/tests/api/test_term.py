import asyncio
from datetime import UTC, datetime
from typing import Any

import pytest
import pytest_asyncio
from httpx2 import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.tenure.write import refresh_tenures
from cadre.model import term_table
from tests.conftest import ClientFactory

BODIES = "/api/1/bodies"
BODY = f"{BODIES}/r/test/chamber"
OTHER = f"{BODIES}/r/test/other"
TERM = {"start_date": "2017-10-24", "end_date": "2021-10-26"}
DE = {"namespace": "rigour", "key": "de"}
CHAMBER = {"namespace": "test", "key": "chamber"}
MEMBER = {"namespace": "test", "key": "member"}
TENURE = "/api/1/tenures/r/test/seat"
SEAT = {
    "position": MEMBER,
    "person": {"namespace": "test", "key": "holder"},
    "facts": {"periodStart": [{"value": "2017-10"}]},
}


@pytest_asyncio.fixture
async def chamber(client: AsyncClient) -> int:
    await client.patch(
        "/api/1/territories/r/rigour/de",
        json={"code": "de", "level": "national", "label": "Germany"},
    )
    body = await client.patch(BODY, json={"label": "Bundestag", "territory": DE})
    return int(body.json()["id"])


@pytest_asyncio.fixture
async def terms(chamber: int) -> str:
    return f"{BODIES}/{chamber}/terms"


@pytest.mark.asyncio
async def test_terms_are_immutable_children_of_the_body(
    client: AsyncClient, chamber: int, conn: AsyncConnection, terms: str
) -> None:
    before = (await client.get(BODY)).json()["changed_at"]
    data = {**TERM, "label": "19th", "source_url": "https://example.org/calendar"}
    response = await client.post(terms, json=data)
    assert response.status_code == 201, response.text
    first = response.json()
    assert first["body_id"] == chamber and data.items() <= first.items()
    changed = (await client.get(BODY)).json()["changed_at"]
    assert changed > before
    # Distinct start months may overlap.
    second = (
        await client.post(terms, json={"start_date": "2017-11", "end_date": "2020"})
    ).json()
    assert second["label"] is None and second["source_url"] is None
    assert (await client.get(terms)).json() == [second, first]
    assert (await client.patch(terms, json=TERM)).status_code == 405
    other = await client.patch(OTHER, json={"label": "Other", "territory": DE})
    wrong = f"{BODIES}/{other.json()['id']}/terms/{first['id']}"
    assert (await client.delete(wrong)).status_code == 404
    target = f"{terms}/{first['id']}"
    assert (await client.delete(target)).status_code == 204
    assert (await client.delete(target)).status_code == 404
    assert (await client.get(BODY)).json()["changed_at"] > changed
    assert (await client.get(terms)).json() == [second]
    assert (await client.delete(BODY)).status_code == 204
    assert await conn.scalar(select(term_table.c.id)) is None
    assert (await client.get(terms)).status_code == 404
    assert (await client.post(terms, json=TERM)).status_code == 404


@pytest.mark.asyncio
async def test_terms_use_body_permissions(client_as: ClientFactory, terms: str) -> None:
    reader = await client_as("data-viewer")
    editor = await client_as("data-editor")
    assert (await reader.post(terms, json=TERM)).status_code == 403
    added = await editor.post(terms, json=TERM)
    assert added.status_code == 201
    assert (await editor.get(terms)).json() == [added.json()]
    assert (await reader.get(terms)).json() == [added.json()]
    target = f"{terms}/{added.json()['id']}"
    assert (await reader.delete(target)).status_code == 403
    assert (await editor.delete(target)).status_code == 204


@pytest.mark.asyncio
async def test_both_term_dates_are_required_and_must_allow_a_valid_period(
    client: AsyncClient, terms: str
) -> None:
    for data in [
        {"start_date": "2017"},
        {"end_date": "2021"},
        {**TERM, "start_date": "2017-02-29"},
        {**TERM, "end_date": "2021-13"},
        {**TERM, "end_date": "2021-01-01T10:00:00"},
        {**TERM, "end_date": "2017-10-23"},
        {**TERM, "start_date": "2022"},
    ]:
        response = await client.post(terms, json=data)
        assert response.status_code == 400, response.text
    assert (
        await client.post(terms, json={**TERM, "end_date": "2017"})
    ).status_code == 201


@pytest.mark.asyncio
async def test_a_start_reserves_its_month_or_its_whole_year(
    client: AsyncClient, terms: str
) -> None:
    for start, status in [
        ("2017-10-24", 201),
        ("2017-10-24", 409),
        ("2017-10", 409),
        ("2017-10-01", 409),
        ("2017", 409),
        ("2018", 201),
        ("2018-02", 409),
        ("2018", 409),
    ]:
        response = await client.post(terms, json={**TERM, "start_date": start})
        assert response.status_code == status, response.text
    assert len((await client.get(terms)).json()) == 2


@pytest.mark.parametrize(
    "label, named",
    [
        ("19th Bundestag", "19th Bundestag (2017-10-24 – 2021-10-26)"),
        (None, "2017-10-24 – 2021-10-26"),
    ],
    ids=["by-label-with-period", "by-period-without-label"],
)
@pytest.mark.asyncio
async def test_a_refused_start_names_the_term_it_meets(
    client: AsyncClient, label: str | None, named: str, terms: str
) -> None:
    await client.post(terms, json={**TERM, "label": label})
    response = await client.post(terms, json={**TERM, "start_date": "2017"})
    assert response.status_code == 409
    assert response.json()["detail"] == f"Start date conflicts with {named}"


@pytest.mark.asyncio
async def test_concurrent_additions_cannot_reserve_the_same_month(
    client: AsyncClient, terms: str
) -> None:
    results = await asyncio.gather(
        client.post(terms, json=TERM),
        client.post(terms, json={**TERM, "start_date": "2017"}),
    )
    assert sorted(response.status_code for response in results) == [201, 409]


@pytest.mark.asyncio
async def test_body_merge_combines_calendars_only_when_they_agree(
    client: AsyncClient, chamber: int, terms: str
) -> None:
    other = await client.patch(OTHER, json={"label": "Other", "territory": DE})
    other_id = other.json()["id"]
    other_terms = f"{BODIES}/{other_id}/terms"
    original = (await client.post(terms, json=TERM)).json()
    extra = (
        await client.post(other_terms, json={"start_date": "2021", "end_date": "2025"})
    ).json()
    records = [CHAMBER, {"namespace": "test", "key": "other"}]
    for conflict in [
        {**TERM, "start_date": "2017"},
        {**TERM, "end_date": "2020"},
        {**TERM, "label": "Different"},
    ]:
        added = (await client.post(other_terms, json=conflict)).json()
        assert (
            await client.post(f"{BODIES}/_merge", json={"records": records})
        ).status_code == 409
        assert (
            await client.patch(BODY, json={"same_as": records[1:]})
        ).status_code == 409
        assert (await client.get(terms)).json() == [original]
        assert (
            await client.delete(f"{BODIES}/{other_id}/terms/{added['id']}")
        ).status_code == 204
    await client.post(other_terms, json=TERM)
    response = await client.post(f"{BODIES}/_merge", json={"records": records})
    assert response.status_code == 200, response.text
    assert (await client.get(terms)).json() == [
        {**extra, "body_id": chamber},
        original,
    ]


@pytest_asyncio.fixture
async def legislature(client: AsyncClient, chamber: int) -> None:
    await client.patch("/api/1/body-types/legislature", json={"label": "Legislature"})
    await client.patch(BODY, json={"body_type_code": "legislature"})
    for code, role in [
        ("member", "member"),
        ("head", "head"),
        ("office_holder", "senior"),
    ]:
        data = {"label": code, "role": role, "body_type_code": "legislature"}
        await client.patch(f"/api/1/position-types/legislature.{code}", json=data)
    await client.patch("/api/1/persons/r/test/holder", json={"label": "Member"})
    await client.patch(
        "/api/1/positions/r/test/member",
        json={
            "label": "MP",
            "position_type_code": "legislature.member",
            "body": CHAMBER,
        },
    )


@pytest.mark.asyncio
async def test_calendar_follows_the_direct_body_of_each_legislative_position(
    client: AsyncClient, legislature: None, seeded: None, terms: str
) -> None:
    await client.post(terms, json=TERM)
    created = await client.patch(TENURE, json=SEAT)
    assert created.status_code == 201, created.text
    for key, code, body, expected in [
        ("member", "legislature.member", CHAMBER, TERM["end_date"]),
        ("speaker", "legislature.head", CHAMBER, TERM["end_date"]),
        ("whip", "legislature.office_holder", CHAMBER, TERM["end_date"]),
        ("untyped", None, CHAMBER, None),
        ("minister", "government.minister", CHAMBER, None),
        ("outside", "legislature.member", None, None),
    ]:
        data = {"label": key, "territory": DE, "position_type_code": code}
        if body:
            data["body"] = body
        pos = await client.patch(f"/api/1/positions/r/test/{key}", json=data)
        assert pos.is_success, pos.text
        update = await client.patch(
            TENURE, json={"position": {"namespace": "test", "key": key}}
        )
        assert update.json()["ended_on"] == expected
        assert update.json()["term_end"] is None


@pytest.mark.asyncio
async def test_calendar_does_not_supply_a_fact_or_fold_on_an_inferred_end(
    client: AsyncClient, legislature: None, terms: str
) -> None:
    await client.post(terms, json=TERM)
    tenure = (await client.patch(TENURE, json=SEAT)).json()
    assert tenure["ended_on"] == TERM["end_date"]
    assert tenure["term_end"] is None and tenure["status"] == "unknown"
    assert "periodEnd" not in tenure["facts"]
    end_only = {**SEAT, "facts": {"periodEnd": [{"value": TERM["end_date"]}]}}
    other = await client.patch(f"{TENURE}2", json=end_only)
    assert other.json()["id"] != tenure["id"]
    updated = (
        await client.patch(TENURE, json={"facts": {"endDate": [{"value": "2019"}]}})
    ).json()
    assert updated["ended_on"] == "2019"
    fact_id = updated["facts"]["endDate"][0]["id"]
    assert (await client.delete(f"/api/1/facts/{fact_id}")).is_success
    assert (await client.get(TENURE)).json()["ended_on"] == TERM["end_date"]


@pytest.mark.asyncio
async def test_calendar_edits_reach_exposure_on_the_next_sweep(
    client: AsyncClient,
    legislature: None,
    chamber: int,
    conn: AsyncConnection,
    terms: str,
) -> None:
    await client.patch("/api/1/regimes/A", json={"label": "Example", "issuer": DE})
    rule = {
        "label": "Members",
        "regime_code": "A",
        "scope": "any",
        "levels": ["national"],
        "position_types": [{"type": "legislature.member"}],
        "after_office_minimum": 1,
        "after_office_maximum": 2,
    }
    response = await client.patch("/api/1/rules/A-1", json=rule)
    assert response.is_success, response.text
    tenure = (await client.patch(TENURE, json={**SEAT, "status": "current"})).json()
    url = f"/api/1/tenures/{tenure['id']}/exposure"
    now = datetime(2024, 1, 1, tzinfo=UTC)

    async def exposure() -> dict[str, Any]:
        result: dict[str, Any] = (
            await client.get(url, params={"as_of": "2024-01-01"})
        ).json()
        return result

    initial = await exposure()
    assert initial["ended_on"] is None and initial["windows"][0]["state"] == "exposed"
    term = (await client.post(terms, json=TERM)).json()
    assert await exposure() == initial
    assert await refresh_tenures(conn, now) == 1
    assert await refresh_tenures(conn, now) == 0
    closed = await exposure()
    assert closed["status"] == "current" and closed["ended_on"] == TERM["end_date"]
    assert closed["windows"][0]["state"] == "lapsed"
    assert closed["windows"][0]["former_until"] == "2021-10-28"
    assert (await client.delete(f"{terms}/{term['id']}")).status_code == 204
    assert await refresh_tenures(conn, now) == 1
    assert await exposure() == initial
    await client.post(terms, json={**TERM, "end_date": "2022"})
    assert await refresh_tenures(conn, now) == 1
    assert (await exposure())["ended_on"] == "2022"


@pytest.mark.asyncio
async def test_year_only_calendar_start_cannot_date_a_tenure(
    client: AsyncClient, legislature: None, terms: str
) -> None:
    await client.post(terms, json={**TERM, "start_date": "2017"})
    created = await client.patch(TENURE, json=SEAT)
    assert created.json()["ended_on"] is None
