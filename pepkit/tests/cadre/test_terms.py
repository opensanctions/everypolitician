import pytest

from pepkit.cadre.terms import tenure_facts
from pepkit.wikidata import Claim, Item
from tests.cadre.factories import Row, cited, entity, link, when

SOURCE = "https://example.org/terms"


@pytest.mark.parametrize(
    ("own", "term", "expected"),
    [
        pytest.param(
            {},
            {"P580": [when("2016-11-14")], "P582": [when("2020-11-10")]},
            ("2016-11-14", "2020-11-10"),
            id="undated statement",
        ),
        pytest.param(
            {"P580": when("2016-10-23"), "P582": when("2018-05-01")},
            {"P571": [when("2016-11-14")], "P576": [when("2020-11-10")]},
            ("2016-11-14", "2020-11-10"),
            id="dated statement, elected before the term",
        ),
        pytest.param(
            {}, {"P580": [when("2020-11-13")]}, ("2020-11-13", None), id="running term"
        ),
        pytest.param(
            {},
            {
                "P580": [when("2016-01-01", 9)],
                "P582": [when("2020-11-10"), when("2020-12-01")],
            },
            ("2016", None),
            id="year only, and two ends",
        ),
        pytest.param(
            {"P580": when("2021-01-01")},
            {"P580": [when("2016-11-14")], "P582": [when("2020-11-10")]},
            (None, None),
            id="began after the term",
        ),
        pytest.param(
            {"P582": when("2015-01-01")},
            {"P580": [when("2016-11-14")], "P582": [when("2020-11-10")]},
            (None, None),
            id="ended before the term",
        ),
        pytest.param(
            {},
            {"P580": [when("2020-11-10")], "P582": [when("2016-11-14")]},
            (None, None),
            id="term ends before it starts",
        ),
    ],
)
def test_statement_gets_the_dates_of_its_legislative_term(
    own: Row, term: Row, expected: tuple[str | None, str | None]
) -> None:
    facts = tenure_facts(
        Item("Q1", entity("Q1", "Alex Smith")),
        Claim(link("Q2", P2937=link("Q3"), **own)),
        {"Q3": Item("Q3", entity("Q3", "Twelfth Seimas", **term))},
    )
    found = {prop: [f["value"] for f in values] for prop, values in facts.items()}
    assert found.get("periodStart", [None]) == [expected[0]]
    assert found.get("periodEnd", [None]) == [expected[1]]
    for prop, name in (("P580", "startDate"), ("P582", "endDate")):
        assert (name in facts) == (prop in own)


def test_cabinet_dates_a_statement_without_a_term() -> None:
    linked = {
        "Q3": Item("Q3", entity("Q3", "Seimas", P580=[when("2016-11-14")])),
        "Q4": Item("Q4", entity("Q4", "Cabinet", P571=[when("2016-12-13")])),
    }
    source = Item("Q1", entity("Q1", "Alex Smith"))
    for qualifiers, start in [
        ({"P5054": link("Q4")}, "2016-12-13"),
        ({"P5054": link("Q4"), "P2937": link("Q3")}, "2016-11-14"),
    ]:
        facts = tenure_facts(source, Claim(link("Q2", "normal", **qualifiers)), linked)
        assert [f["value"] for f in facts["periodStart"]] == [start]


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        (["2016-10-09"], ["2016-10-09"]),
        (["2016-10-23", "2016-10-09"], ["2016-10-23"]),
        ([], []),
    ],
    ids=["one day", "two rounds", "no date"],
)
def test_last_round_of_the_election_dates_the_mandate(
    days: list[str], expected: list[str]
) -> None:
    election = Item("Q3", entity("Q3", "Election", P585=[when(d) for d in days]))
    source = Item("Q1", entity("Q1", "Alex Smith"))
    facts = tenure_facts(source, Claim(link("Q2", P2715=link("Q3"))), {"Q3": election})
    found = facts.get("electionDate", [])
    assert [f["value"] for f in found] == expected
    assert {f["source_url"] for f in found} <= {election.revision_url}


@pytest.mark.parametrize("prop", ["P2868", "P3831", "P5102"])
def test_standing_in_is_a_role(prop: str) -> None:
    claim = Claim(link("Q2", "normal", **{prop: link("Q4676846")}))
    facts = tenure_facts(Item("Q1", entity("Q1", "Alex Smith")), claim, {})
    assert [f["value"] for f in facts["role"]] == ["Acting"]


def test_statement_naming_several_terms_gets_no_period() -> None:
    statement = link("Q2", P2937=link("Q3"))
    statement["qualifiers"]["P2937"].append(link("Q4")["mainsnak"])
    terms = {
        q: Item(q, entity(q, "Term", P580=[when("2016-11-14")])) for q in ("Q3", "Q4")
    }
    facts = tenure_facts(
        Item("Q1", entity("Q1", "Alex Smith")), Claim(statement), terms
    )
    assert facts.keys() == {"sourceUrl"}


def test_period_cites_the_term() -> None:
    term = entity(
        "Q3",
        "Twelfth Seimas",
        P580=[cited(when("2016-11-14"), SOURCE)],
        P582=[when("2020-11-10")],
    )
    item = Item("Q3", term)
    facts = tenure_facts(
        Item("Q1", entity("Q1", "Alex Smith")),
        Claim(link("Q2", P2937=link("Q3"))),
        {"Q3": item},
    )
    assert facts["periodStart"][0]["source_url"] == SOURCE
    assert facts["periodEnd"][0]["source_url"] == item.revision_url
