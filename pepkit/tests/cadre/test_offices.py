from typing import Any
from unittest.mock import Mock

from cadet import Position

from pepkit.cadre.offices import load_offices, select_offices
from pepkit.wikidata import Item
from tests.cadre.factories import entity

STAMP = "2026-01-01T00:00:00Z"
Row = dict[str, Any]


def position(id: int, code: str | None, territory: int = 1, **record: str) -> Position:
    ref = {"namespace": "wikidata", "key": f"Q{id}", **record}
    return Position.model_validate(
        {
            "id": id,
            "position_type_code": code,
            "territory_id": territory,
            "receiving_territory_id": None,
            "body_id": None,
            "label": f"Office {id}",
            "status": "active",
            "dissolution_date": None,
            "expected_size": None,
            "records": [{**ref, "created_at": STAMP, "updated_at": STAMP}],
            "created_at": STAMP,
            "updated_at": STAMP,
            "changed_at": STAMP,
        }
    )


def test_only_typed_positions_in_scope_are_selected() -> None:
    client = Mock()
    client.all_positions.return_value = [
        position(1, "government.minister"),
        position(2, None),
        position(3, "unclassified"),
        position(4, "honour"),
        position(5, "government.minister", territory=2),
        position(6, "government.minister", namespace="ep", key="mt-1"),
    ]
    client.position_exposure.side_effect = lambda i: Mock(in_scope=i != 4)
    assert [p.id for p in select_offices(client, {1})] == [1]


def test_an_item_that_stands_for_several_positions_is_left_out() -> None:
    wd = Mock()
    merged = {"Q1": "Q1", "Q2": "Q3", "Q3": "Q3"}
    wd.fetch_items.side_effect = lambda keys: {
        q: Item(q, entity(merged[q], "Office")) for q in keys
    }
    positions = [position(i, "government.minister") for i in (1, 2, 3)]
    assert list(load_offices(wd, positions).items) == ["Q1"]
