from typing import Any
from unittest.mock import Mock

import pytest

from pepkit.leadership import Body, Role, Roles, collect
from pepkit.wikidata import Item


def link(qid: str, guid: str = "", **scope: str) -> dict[str, Any]:
    return {
        "mainsnak": {"datavalue": {"value": {"id": qid}}},
        "id": guid,
        "rank": "normal",
        "qualifiers": {
            prop: [link(target)["mainsnak"]] for prop, target in scope.items()
        },
    }


def item(qid: str, **claims: list[dict[str, Any]]) -> Item:
    return Item(qid, {"id": qid, "claims": claims})


HEAD = Role("head", "President", None)


@pytest.mark.parametrize("target", ["Q2", "Q3", None])
def test_reviewed_office(target: str | None) -> None:
    wd = Mock()
    service = Mock()
    service.batches.return_value = []
    items = {"Q4": item("Q4", P31=[link("Q5")], P39=[link("Q6", "Q4$term")])}
    if target:
        items["Q6"] = item("Q6", P2389=[link("Q1"), link(target)])
    wd.fetch_items.side_effect = lambda keys: {k: items[k] for k in keys if k in items}
    roles = Roles({"P488": HEAD}, {}, offices={"Q6": HEAD}, co_targets={"Q6": {"Q2"}})
    body = Body(item("Q1", P488=[link("Q4", "Q1$seat")]), "un", roles)
    collect(wd, service, {"Q1": body})
    if target == "Q2":
        assert body.offices[HEAD].item == items["Q6"]
        assert {t.key for t in body.offices[HEAD].terms} == {"Q1-seat", "Q4-term"}
        assert not body.issues
    else:
        assert body.issues and not body.offices


def test_party_qualifier_requires_an_office() -> None:
    wd = Mock()
    service = Mock()
    service.batches.side_effect = [[], [{"person": Mock(qid="Q4")}], []]
    holder = item(
        "Q4",
        P31=[link("Q5")],
        P102=[link("Q1")],
        P39=[
            link("Q7", "Q4$leader", P102="Q1"),
            link("Q8", "Q4$other", P102="Q1"),
            link("Q7", "Q4$ambiguous", P102="Q1", P108="Q9"),
            link("Q7", "Q4$unscoped"),
        ],
    )
    wd.fetch_items.side_effect = lambda keys: {"Q4": holder} if "Q4" in keys else {}
    roles = Roles({}, {"Q7": HEAD}, qualifiers=("P108", "P102"))
    body = Body(item("Q1"), "Q10", roles)
    collect(wd, service, {"Q1": body})
    assert [t.key for t in body.offices[HEAD].terms] == ["Q4-leader"]
    assert {q for q, _ in body.issues} == {"Q4$other", "Q4$ambiguous"}
    assert "pq:P102" in service.batches.call_args_list[1].args[1]("wd:Q1")
