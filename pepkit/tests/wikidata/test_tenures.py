from unittest.mock import Mock

import pytest

from pepkit.wikidata import Claim, Item
from pepkit.wikidata.positions import Role, Roles
from pepkit.wikidata.tenures import (
    Body,
    collect,
    read_holders,
)
from tests.wikidata.factories import item, link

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


def test_statements_of_body_office_and_person_reach_one_position() -> None:
    organisation = item(
        "Q10",
        P2388=[link("Q20")],
        P488=[link("Q30", "Q10$chair"), link("Q31", "Q10$other")],
    )
    office = item(
        "Q20",
        P2389=[link("Q10")],
        P1308=[
            link("Q30", "Q20$holder"),
            link("Q31", "Q20$deprecated") | {"rank": "deprecated"},
        ],
    )
    person = item(
        "Q30",
        P31=[link("Q5")],
        P39=[link("Q20", "Q30$term")],
        P108=[
            link("Q10", "Q30$employment", P2868="Q50"),
            link("Q10", "Q30$position", P39="Q50"),
            link("Q10", "Q30$bad", P39="Q50", P2868="Q51"),
        ],
        P463=[link("Q10", "Q30$member")],
    )
    items = {
        "Q20": office,
        "Q30": person,
        "Q31": item("Q31", P31=[link("Q5")]),
    }
    wd, service = Mock(), Mock()
    wd.fetch_items.side_effect = lambda keys: {q: items[q] for q in keys if q in items}
    service.batches.return_value = []
    generic = {"Q50": HEAD, "Q51": Role("other", "Other")}
    roles = Roles({"P488": HEAD}, generic, offices={"Q20": HEAD})
    body = Body(organisation, "un", roles)
    collect(wd, service, {"Q10": body})
    (position,) = body.offices.values()
    assert position.item == office
    assert sorted((t.holder.qid, t.key) for t in position.terms) == [
        ("Q30", "Q10-chair"),
        ("Q30", "Q20-holder"),
        ("Q30", "Q30-employment"),
        ("Q30", "Q30-position"),
        ("Q30", "Q30-term"),
        ("Q31", "Q10-other"),
    ]
    assert body.issues == [("Q30-bad", "ambiguous or unknown role on P108")]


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


def test_holders_of_many_offices_are_read_from_both_sides() -> None:
    offices = [
        item(
            "Q20",
            P1308=[
                link("Q30", "Q20$holder"),
                link("Q32", "Q20$company"),
                link("Q31", "Q20$acting", P2868="Q4895105"),
                link("Q31", "Q20$wrong") | {"rank": "deprecated"},
                link("Q99", "Q20$other"),
            ],
        ),
        Item("Q21", item("Q22").data),
        item("Q23"),
    ]
    holders = [
        item(
            "Q30",
            P31=[link("Q5")],
            P39=[
                link("Q20", "Q30$first"),
                link("Q21", "Q30$redirect"),
                link("Q22", "Q30$canonical"),
                link("Q24", "Q30$elsewhere"),
                link("Q20", ""),
            ],
        ),
        item("Q31", P31=[link("Q5")]),
        item("Q32", P31=[link("Q43229")]),
    ]
    result = read_holders(offices, holders)
    found = {q: [t.key for t in p.terms] for q, p in result.standalone.items()}
    assert found == {
        "Q20": ["Q30-first", "Q20-holder", "Q20-acting"],
        "Q22": ["Q30-redirect", "Q30-canonical"],
        "Q23": [],
    }
    acting = [t.key for t in result.appointments() if t.capacity]
    assert acting == ["Q20-acting"]
