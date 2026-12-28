from typing import Any
from unittest.mock import Mock

import pytest
from followthemoney import model

from pepkit.cadre.facts import ORIGIN, FactBuilder, write_record
from pepkit.cadre.records import wd_ref
from pepkit.wikidata import Item
from tests.cadre.factories import entity


def test_name_parts_keep_one_spelling_per_claim_in_any_order() -> None:
    register = "https://example.org/register"
    profile = "http://example.org/profile"
    person = entity("Q100", "Alex Smith")
    claims = [
        ([("fr", "Jean"), ("de", "Johann")], register),
        ([("fr", "Li"), ("mul", "Lee")], register),
        ([("en", " Lee "), ("fr", "Li")], profile),
    ]
    for order in (claims, claims[::-1]):
        builder = FactBuilder(model["Person"], Item("Q100", person))
        for labels, source in order:
            builder.labels("middleName", labels, source)
        parts = builder.facts["middleName"]
        assert {(f["value"], f["lang"]) for f in parts} == {
            ("Jean", "fra"),
            ("Lee", "eng"),
        }
        winner = next(f for f in parts if f["lang"] == "eng")
        assert winner["source_url"] == profile and winner["original_value"] == " Lee "


def test_values_are_sent_as_cadre_stores_them() -> None:
    """A value cleans to what cleaning it again on write would store."""
    builder = FactBuilder(model["Territory"], Item("Q1", entity("Q1", "X")))
    builder.add("alias", "'''Lugagnano Val d'Arda'''", lang="ita")
    assert [f["value"] for f in builder.facts["alias"]] == ["Lugagnano Val d'Arda"]


STORED: dict[str, Any] = {
    "id": 1,
    "author": 5,
    "origin": ORIGIN,
    "namespace": "wikidata",
    "key": "Q1",
    "rank": "web",
    "value": "Old name",
    "lang": "eng",
}


@pytest.mark.parametrize(
    ("change", "retired"),
    [
        ({}, True),
        ({"lang": "fra"}, True),
        ({"value": "New name"}, False),
        ({"author": 6}, False),
        ({"origin": "other"}, False),
        ({"key": "Q2"}, False),
        ({"rank": "deprecated"}, False),
    ],
    ids=[
        "no longer sent",
        "in another language",
        "still sent",
        "of another account",
        "of another job",
        "from another record",
        "deprecated already",
    ],
)
def test_a_refresh_retires_only_what_it_wrote_and_no_longer_sends(
    change: dict[str, Any], retired: bool
) -> None:
    client = Mock()
    stored = {"name": [STORED | change], "website": [STORED]}
    client.write.return_value.json.return_value = {"facts": stored}
    facts = {"name": [{"value": "New name", "lang": "eng"}]}
    write_record(client, 5, "persons", wd_ref("Q1"), {"facts": facts}, {"name"})
    deleted = [call.args for call in client.post.call_args_list]
    assert deleted == ([("facts/_delete", {"ids": [1]})] if retired else [])


@pytest.mark.parametrize("folded", [True, False])
def test_a_tenure_cadre_holds_only_gets_facts(folded: bool) -> None:
    """Its person and position can be shared with another source."""
    client = Mock()
    client.write.return_value.json.return_value = {"facts": {}}
    ref, body = wd_ref("Q1"), {"facts": {}, "person": wd_ref("Q2")}
    write_record(client, 5, "tenures", ref, body, set(), folded=folded)
    sent = {"facts": {}} if folded else body
    client.write.assert_called_once_with("tenures", ref, sent)
