from datetime import date
from unittest.mock import Mock

from pepkit.wikidata.orgs import related
from tests.wikidata.factories import item, link


def test_organisation_relationships_are_bounded() -> None:
    a = item("Q1", P127=[link("Q2")], P361=[link("Q3") | {"rank": "deprecated"}])
    b = item("Q2", P749=[link("Q1")], P361=[link("Q4")])
    c = item("Q4")
    wd = Mock()
    wd.fetch_items.side_effect = [{"Q2": b}, {"Q4": c}]
    assert related(wd, [a], date(2026, 1, 1), depth=3) == {"Q2": b, "Q4": c}
    assert [call.args[0] for call in wd.fetch_items.call_args_list] == [["Q2"], ["Q4"]]
