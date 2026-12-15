from datetime import date
from typing import Any
from unittest.mock import Mock

import pytest

from pepkit.orgs import related
from pepkit.positions import Role, Roles
from pepkit.tenures import Body, collect, from_organisation, from_person, from_position
from pepkit.wikidata import Claim, Item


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
    return Item(qid, {"id": qid, "labels": {}, "claims": claims})


HEAD = Role("head", "President")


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


def test_three_entry_points_preserve_statement_owners() -> None:
    organisation = item(
        "Q10",
        P2388=[link("Q20")],
        P488=[link("Q30", "Q10$chair"), link("Q31", "Q10$other")],
    )
    office = item("Q20", P2389=[link("Q10")], P1308=[link("Q30", "Q20$holder")])
    person = item(
        "Q30",
        P31=[link("Q5")],
        P39=[link("Q20", "Q30$term")],
        P108=[link("Q10", "Q30$employment", P2868="Q50")],
        P463=[link("Q10", "Q30$member")],
    )
    items = {
        "Q10": organisation,
        "Q20": office,
        "Q30": person,
        "Q31": item("Q31", P31=[link("Q5")]),
    }
    wd = Mock()
    wd.fetch_items.side_effect = lambda keys: {q: items[q] for q in keys if q in items}
    service = Mock()
    service.batches.return_value = []
    roles = Roles({"P488": HEAD}, {"Q50": HEAD}, offices={"Q20": HEAD})

    def resolve(org: Item) -> Body:
        return Body(org, "un", roles)

    by_body = from_organisation(wd, service, resolve(organisation))
    by_person = from_person(wd, service, person, resolve)
    by_office = from_position(wd, service, office, resolve)
    for result in (by_body, by_person, by_office):
        found = [t.key for t in result.appointments() if t.holder.qid == "Q30"]
        assert sorted(found) == [
            "Q10-chair",
            "Q20-holder",
            "Q30-employment",
            "Q30-term",
        ]
        assert ("Q30-member", "unqualified P463") in result.bodies["Q10"].leads
    assert {t.holder.qid for t in by_person.appointments()} == {"Q30"}
    assert ("Q31", "other holder via P488") in by_person.bodies["Q10"].leads
    assert {t.holder.qid for t in by_body.appointments()} == {"Q30", "Q31"}


def test_only_reverse_paths_and_role_conflicts() -> None:
    org = item("Q10", P2388=[link("Q20")])
    office = item(
        "Q20",
        P1308=[
            link("Q30", "Q20$holder"),
            link("Q31", "Q20$deprecated") | {"rank": "deprecated"},
        ],
    )
    person = item(
        "Q30",
        P31=[link("Q5")],
        P108=[
            link("Q10", "Q30$bad", P39="Q50", P2868="Q51"),
            link("Q10", "Q30$other", P39="Q50"),
        ],
        P102=[link("Q10", "Q30$member")],
    )
    wd = Mock()
    docs = {"Q10": org, "Q20": office, "Q30": person}
    wd.fetch_items.side_effect = lambda keys: {q: docs[q] for q in keys}
    service = Mock()
    service.batches.side_effect = [
        [{"office": Mock(qid="Q20")}],
        [{"body": Mock(qid="Q10")}],
        [],
    ]
    roles = Roles(
        {}, {"Q50": HEAD, "Q51": Role("other", "Other")}, offices={"Q20": HEAD}
    )
    result = from_person(wd, service, person, lambda i: Body(i, "eu", roles))
    assert {t.key for t in result.appointments()} == {"Q20-holder", "Q30-other"}
    assert ("Q30-bad", "ambiguous or unknown role on P108") in result.bodies[
        "Q10"
    ].issues
    assert not result.standalone


def test_repeated_discovery_and_temporary_roles() -> None:
    body = Body(item("Q1"), "un", Roles({}, {}))
    person = item("Q2", P31=[link("Q5")])
    for path in ("seat", "person", "seat"):
        body.add(
            HEAD,
            body.item,
            Claim(link("Q2", "Q1$seat")),
            person,
            prop="P488",
            path=path,
        )
    for q in ("Q4895105", "Q3153784"):
        body.add(
            HEAD, body.item, Claim(link("Q2", "Q1$" + q, P2868=q)), person, prop="P488"
        )
    assert len(body.offices[HEAD].terms) == 1
    assert body.offices[HEAD].terms[0].paths == {"seat", "person"}
    assert {r for _, r in body.issues} == {
        "review acting appointment",
        "review interim appointment",
    }


def test_organisation_relationships_are_bounded() -> None:
    a = item("Q1", P127=[link("Q2")], P361=[link("Q3") | {"rank": "deprecated"}])
    b = item("Q2", P749=[link("Q1")], P361=[link("Q4")])
    c = item("Q4")
    wd = Mock()
    wd.fetch_items.side_effect = [{"Q2": b}, {"Q4": c}]
    assert related(wd, [a], date(2026, 1, 1), depth=3) == {"Q2": b, "Q4": c}
    assert [call.args[0] for call in wd.fetch_items.call_args_list] == [["Q2"], ["Q4"]]


def test_reviewed_envoy_is_scoped_to_issuer() -> None:
    service = Mock()
    service.batches.return_value = []
    wd = Mock()
    office = item(
        "Q20",
        P361=[link("Q10")],
        P1001=[link("Q11")],
        P1308=[link("Q30", "Q20$holder")],
    )
    items = {"Q20": office, "Q30": item("Q30", P31=[link("Q5")])}
    wd.fetch_items.side_effect = lambda keys: {q: items[q] for q in keys}
    envoy = Role("envoy", "Special Envoy")
    issuer = Body(item("Q10"), "un", Roles({}, {}, offices={"Q20": envoy}))
    destination = Body(item("Q11"), "Q11", Roles({}, {}))
    collect(wd, service, {"Q10": issuer, "Q11": destination})
    assert issuer.offices[envoy].terms[0].key == "Q20-holder"
    assert not destination.offices
