import pytest

from pepkit.cadre.records import wd_ref
from pepkit.cadre.terms import position_facts, tenure_facts
from pepkit.wikidata import Claim, Item
from tests.cadre.factories import Row, cited, claim, entity, label, link, when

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


def test_office_is_described_with_its_citations() -> None:
    office = entity(
        "Q200",
        "Mayor of Example",
        P571=[cited(when("1900-00-00", 9), SOURCE)],
        P576=[when("2012-01-01")],
        P1342=[claim({"amount": "+2"}), claim({"amount": "+1"}, "preferred")],
    )
    office["aliases"]["en"] = [label("Example mayor")]
    office["descriptions"] = {
        "en": label(" "),
        "de": label("Bürgermeister der Stadt", "de"),
        "fr": label("maire de la ville", "fr"),
    }
    item = Item("Q200", office)
    facts = position_facts(item, [wd_ref("Q201")])
    assert {k: [f["value"] for f in v] for k, v in facts.items()} == {
        "name": ["Mayor of Example"],
        "alias": ["Example mayor"],
        "description": ["maire de la ville"],
        "wikidataId": ["Q200", "Q201"],
        "inceptionDate": ["1900"],
        "dissolutionDate": ["2012-01-01"],
        "numberOfSeats": ["1"],
    }
    assert facts["wikidataId"][1]["rank"] == "deprecated"
    assert facts["inceptionDate"][0]["source_url"] == SOURCE
    assert facts["name"][0]["source_url"] == item.revision_url


def test_term_is_described_and_cites_its_statement() -> None:
    group = entity("Q301", "")
    group["labels"] = {
        "fr": label("Groupe bleu", "fr"),
        "mul": label("Blue group", "mul"),
    }
    linked = {
        "Q300": Item("Q300", entity("Q300", "South")),
        "Q301": Item("Q301", group),
    }
    qualifiers = {
        "P580": when("1998-06-00", 10),
        "P582": when("2002-05-04"),
        "P768": link("Q300"),
        "P4100": link("Q301"),
    }
    statement = cited(link("Q2", "normal", **qualifiers), SOURCE)
    source = Item("Q1", entity("Q1", "Alex Smith"))
    facts = tenure_facts(source, Claim(statement), linked)
    assert {k: [(f["value"], f["lang"]) for f in v] for k, v in facts.items()} == {
        "startDate": [("1998-06", None)],
        "endDate": [("2002-05-04", None)],
        "constituency": [("South", "eng")],
        "politicalGroup": [("Blue group", "mul")],
    }
    assert {f["source_url"] for v in facts.values() for f in v} == {SOURCE}


@pytest.mark.parametrize("urls", [(SOURCE,), ()], ids=["cited", "uncited"])
def test_term_that_says_nothing_keeps_its_source(urls: tuple[str, ...]) -> None:
    source = Item("Q1", entity("Q1", "Alex Smith"))
    facts = tenure_facts(source, Claim(cited(link("Q2"), *urls)), {})
    expected = urls[0] if urls else source.revision_url
    assert [f["value"] for f in facts.pop("sourceUrl")] == [expected]
    assert not facts
