from followthemoney import model

from pepkit.cadre.facts import FactBuilder
from pepkit.wikidata import Item
from tests.cadre.factories import entity


def test_name_parts_keep_the_best_spelling_in_any_order() -> None:
    register = "https://example.org/register"
    profile = "http://example.org/profile"
    person = entity("Q100", "Alex Smith")
    claims = [
        ([("fr", "Jean"), ("de", "Jean"), ("mul", "Lee")], register),
        ([("en", " Lee "), ("fr", "Lee")], profile),
    ]
    for order in (claims, claims[::-1]):
        builder = FactBuilder(model["Person"], Item("Q100", person))
        for labels, source in order:
            builder.labels("middleName", labels, source)
        parts = builder.facts["middleName"]
        assert {(f["value"], f["lang"]) for f in parts} == {
            ("Jean", "fra"),
            ("Jean", "deu"),
            ("Lee", "eng"),
        }
        winner = next(f for f in parts if f["lang"] == "eng")
        assert winner["source_url"] == profile and winner["original_value"] == " Lee "


def test_values_are_sent_as_cadre_stores_them() -> None:
    """A value cleans to what cleaning it again on write would store."""
    builder = FactBuilder(model["Territory"], Item("Q1", entity("Q1", "X")))
    builder.add("alias", "'''Lugagnano Val d'Arda'''", lang="ita")
    assert [f["value"] for f in builder.facts["alias"]] == ["Lugagnano Val d'Arda"]
