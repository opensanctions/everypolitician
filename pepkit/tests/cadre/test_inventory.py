import json
from contextlib import nullcontext
from unittest.mock import Mock, patch

import pytest
from cadet import Body, Position, Status, Tenure, TenureStatus

from pepkit.__main__ import main


def test_inventory(capsys: pytest.CaptureFixture[str]) -> None:
    client = Mock()
    client.get_territory.return_value = Mock(id=1, code="lu")

    def children(path: str, params: dict[str, list[int]]) -> list[dict[str, int]]:
        assert path == "territories"
        return [{"id": i + 1} for i in params["parent"] if i < 3]

    client.pages.side_effect = children
    client.all_bodies.return_value = [
        Body.model_construct(
            id=2,
            label="Body",
            territory_id=1,
            body_type_code=None,
            status=Status.active,
            records=[],
        )
    ]
    positions = [
        Position.model_construct(
            id=i,
            label=str(i),
            territory_id=1,
            status=Status.active if i != 4 else Status.historical,
            position_type_code=None,
            records=[],
        )
        for i in range(1, 102)
    ]
    client.all_positions.return_value = positions

    def term(i: int, status: TenureStatus, start: str | None = None) -> Tenure:
        return Tenure.model_construct(
            id=i,
            position_id=i,
            person_id=1,
            status=status,
            start_date=start,
            end_date=None,
            term_start=None,
            term_end=None,
            declaration_date=None,
        )

    terms = [
        term(1, TenureStatus.current, "2015"),
        term(2, TenureStatus.unknown, "2016"),
        term(3, TenureStatus.ended, "2010"),
        term(5, TenureStatus.unknown),
        term(101, TenureStatus.unknown),
    ]
    terms[-1].term_start = "2014"

    def select(position: list[int], status: TenureStatus | None) -> list[Tenure]:
        return [
            t
            for t in terms
            if t.position_id in position and (not status or t.status == status)
        ]

    client.all_tenures.side_effect = select

    def run(*args: str) -> str:
        with patch("pepkit.__main__.connect", return_value=nullcontext(client)):
            main(list(args))
        return capsys.readouterr().out

    summary = json.loads(run("inventory", "lu"))
    assert summary["territories"] == 3 and summary["persons"] == 1
    assert summary["tenures"]["total"] == 5
    assert summary["positions"]["without_current_holder"] == 99
    assert client.all_tenures.call_count == 2
    assert json.loads(run("bodies", "1", "--exact", "--untyped"))["id"] == 2
    client.all_bodies.assert_called_with(territory=[1], aligned=False, body_type=None)
    missing = [
        json.loads(line)
        for line in run("positions", "lu", "--no-current", "--body", "2").splitlines()
    ]
    assert len(missing) == 99 and missing[0]["id"] == 2
    assert missing[0]["tenures"]["unknown"] == 1
    assert missing[1]["tenures"]["ended"] == 1
    assert sum(missing[3]["tenures"].values()) == 0
    assert json.loads(run("tenures", "lu", "--undated"))["id"] == 5
    assert (
        json.loads(
            run("tenures", "lu", "--open-before", "2016-05-01", "--status", "unknown")
        )["id"]
        == 101
    )
    assert run("tenures", "lu", "--open-before", "2015", "--position", "1") == ""
    client.all_positions.return_value = []
    assert run("positions", "lu", "--type", "government.minister") == ""
    client.all_positions.assert_called_with(
        territory=[1, 2, 3],
        aligned=None,
        position_type="government.minister",
        body=None,
    )
