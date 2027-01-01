from unittest.mock import Mock

import pytest
from cadet import NotFound, RecordRef

from pepkit.cadre.publish import UnresolvedOffice, office_record
from pepkit.cadre.records import wd_ref
from pepkit.wikidata import Item
from pepkit.wikidata.diplomacy import Diplomacy
from tests.cadre.factories import Row, entity, link

TERRITORIES = {"Q400": 1, "Q401": 2, "Q402": 2}
POSITIONS = {"Q203": 10, "Q204": 10, "Q205": 11}


@pytest.fixture
def client() -> Mock:
    def reader(held: dict[str, int]) -> Mock:
        def read(ref: RecordRef) -> Mock:
            if ref.key not in held:
                raise NotFound(Mock(), "Unknown QID", [])
            return Mock(id=held[ref.key])

        return Mock(side_effect=read)

    cadre = Mock(get_territory=reader(TERRITORIES), get_position=reader(POSITIONS))
    cadre.ref.side_effect = lambda ns, key: RecordRef(namespace=ns, key=key)
    return cadre


@pytest.mark.parametrize(
    ("claims", "expected"),
    [
        ({"P1001": [link("Q400")], "P17": [link("Q401")]}, "Q400"),
        ({"P17": [link("Q401")]}, "Q401"),
        ({"P1001": [link("Q401"), link("Q402")]}, "Q401"),
        (
            {"P1001": [link("Q404")], "P17": [link("Q401")]},
            "unresolved P1001 territory Q404",
        ),
        (
            {"P1001": [link("Q400"), link("Q401")]},
            "conflicting P1001 territories",
        ),
        ({"P2389": [link("Q400")], "P17": [link("Q401")]}, "Q400"),
        ({"P2389": [link("Q404")], "P17": [link("Q401")]}, "Q401"),
        ({"P1001": [link("Q401")], "P2389": [link("Q400")]}, "Q401"),
        ({}, "missing jurisdiction and country"),
    ],
    ids=[
        "jurisdiction before country",
        "country",
        "two items of one territory",
        "a place cadre lacks",
        "several territories",
        "the territory it directs before the country",
        "directs something that is no territory",
        "jurisdiction before what it directs",
        "no place",
    ],
)
def test_a_new_office_needs_one_certain_territory(
    client: Mock, claims: dict[str, list[Row]], expected: str
) -> None:
    office = Item("Q200", entity("Q200", "Mayor", **claims))
    if expected.startswith("Q"):
        data, existing = office_record(client, office, {"Q200"}, {}, Diplomacy())
        assert data["territory"] == wd_ref(expected)
        assert existing is None
    else:
        with pytest.raises(UnresolvedOffice, match=expected):
            office_record(client, office, {"Q200"}, {}, Diplomacy())


def test_an_office_cadre_holds_is_never_moved(client: Mock) -> None:
    office = Item("Q204", entity("Q203", "Mayor", P17=[link("Q401")]))
    data, existing = office_record(client, office, {"Q204"}, {}, Diplomacy())
    assert existing == 10
    assert data.keys() == {"facts", "same_as"}
    assert data["same_as"] == [wd_ref("Q204")]


def test_a_redirect_between_two_positions_is_refused(client: Mock) -> None:
    office = Item("Q205", entity("Q203", "Mayor", P17=[link("Q401")]))
    with pytest.raises(UnresolvedOffice, match="redirect would merge"):
        office_record(client, office, {"Q205"}, {}, Diplomacy())
