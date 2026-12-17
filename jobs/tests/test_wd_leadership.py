from datetime import date
from io import StringIO
from pathlib import Path
from unittest.mock import Mock

import pytest
from cadet import Level
from pepkit.wikidata import Claim, Item
from pepkit.wikidata.positions import generic_positions
from pepkit.wikidata.tenures import Body, Research, compare

from jobs import wd_io, wd_party
from jobs.wd_io_screen import candidates
from jobs.wikidata.evidence import write_evidence
from jobs.wikidata.publish import Publisher, namespace, prepare_term, review_dates
from jobs.wikidata.report import Report, publish_bodies
from jobs.wikidata.runner import Session
from tests.test_wd_person import Row, entity, link, term, when
from tests.test_wd_soe import company, country


def test_public_joint_ownership() -> None:
    scope = country()
    direct = {"P127": [link("Q183"), link("Q9")]}
    assert scope.jurisdiction(company(**direct), {})[0] is None
    scope.areas["Q9"] = scope.areas["Q9"].model_copy(update={"level": Level.regional})
    area, reason = scope.jurisdiction(company(**direct), {})
    assert area == "Q183" and "joint national and regional" in reason
    assert scope.jurisdiction(company(P1001=[link("Q9")], **direct), {})[0] is None
    foreign = Item("Q6", entity("Q6", "Owner", P17=[link("Q7")]))
    direct["P127"].append(link("Q6"))
    assert scope.jurisdiction(company(**direct), {"Q6": foreign})[0] is None
    assert scope.jurisdiction(company(P31=[], **direct), {})[0] is None


def test_party_jurisdiction() -> None:
    def area(**claims: list[Row]) -> str | None:
        item = company(**({"P31": [link("Q7278")]} | claims))
        return wd_party.jurisdiction(
            item, "Q183", country().areas, {"Q7278"}, {"Q2"}, date(2026, 1, 1)
        )[0]

    assert area(P361=[link("Q4")]) == "Q183"
    assert area(P749=[link("Q2")]) is None
    assert area(P361=[link("Q2")], P131=[link("Q9")]) == "Q9"
    assert area(P131=[link("Q7")]) is None
    assert area(P17=[link("Q183"), link("Q7")]) is None
    assert area(P31=[link("Q7278", P582=when("1999-01-01"))]) is None
    assert area(P576=[when("1999-01-01")]) is None


def test_party_roles() -> None:
    roles = wd_party.ROLES
    board = roles.seats["P3320"]
    assert (
        roles.qualify(board, Claim(link("Q1", P2868=link("Q388338"))))
        == wd_party.TREASURER
    )
    assert roles.qualify(board, Claim(link("Q1", P2868=link("Q123")))) is None
    assert wd_party.ALIGNMENTS.get(roles.seats["P488"].key) is None
    assert wd_party.ALIGNMENTS.get(roles.generic["Q1553195"].key) == "party.head"
    assert "P102" not in roles.seats


def test_registry_scope_and_heads() -> None:
    client, wd = Mock(), Mock()
    wd.fetch_items.return_value = {
        "Q8880": Item("Q8880", entity("Q8880", "Commission", P17=[link("Q31")]))
    }
    report = Report("eu", StringIO())
    api = Session(client, wd, Mock(), 1)
    job, bodies = wd_io.discover(api, report, set())
    assert job.territory_namespace == "rigour"
    body = bodies["Q8880"]
    assert body.area == "eu"
    assert body.roles.offices["Q8882"] == body.roles.seats["P488"]
    assert wd_io.ALIGNMENTS.get(body.roles.seats["P3975"].key) == "io.senior_official"
    assert (
        wd_io.ALIGNMENTS.get(wd_io.REGISTRY["Q1065"].roles().seats["P3975"].key)
        == "io.head"
    )
    with pytest.raises(ValueError):
        wd_io.discover(api, report, {"Q1065"})


def test_empty_party_is_reported_only() -> None:
    client, wd, service = Mock(), Mock(), Mock()
    service.batches.return_value = []
    wd.fetch_items.return_value = {}
    report = Report("de", StringIO())
    body = Body(company(), "Q183", wd_party.ROLES)
    publish_bodies(
        client,
        wd,
        service,
        Mock(),
        {"Q100": body},
        report,
        1,
        False,
        require_holder=True,
    )
    assert report.counts == {"review": 1}
    client.write.assert_not_called()


def test_conflicting_dates_are_reviewed() -> None:
    body = Body(company(), "Q183", wd_party.ROLES)
    holder = Item("Q5", entity("Q5", "Person", P31=[link("Q5")]))
    for key, end in [("seat", "2016-12-31"), ("role", "2017-01-01")]:
        claim = Claim(term(key, "Q5", P580=when("2007-01-01"), P582=when(end)))
        body.add(wd_party.LEADER, body.item, claim, holder, prop="P488")
    office = body.offices[wd_party.LEADER]
    review_dates(body, office)
    assert len(office.terms) == 2
    assert body.issues == [
        ("Q100-seat Q100-role", "inconsistent term dates for leader")
    ]


@pytest.mark.parametrize(
    ("a", "b", "reason"),
    [
        (
            ("2020-05-01", "2021-06-01"),
            ("2020-05-01", "2021-06-02"),
            "inconsistent term dates",
        ),
        (("2020-05-01", ""), ("2020-05-01", "2021-06-02"), "corroborating evidence"),
        (("2020-05-01", ""), ("2020", ""), "imprecise evidence"),
        (("2020-05-01", ""), ("", ""), "undated evidence"),
        (("2020-05-01", "2020-12-01"), ("2021-01-01", ""), "separate service"),
        (
            ("2010-01-01", "2025-01-01"),
            ("2020-01-01", "2021-01-01"),
            "overlapping service",
        ),
    ],
)
def test_evidence_comparisons(
    a: tuple[str, str], b: tuple[str, str], reason: str
) -> None:
    body = Body(company(), "Q183", wd_party.ROLES)
    holder = Item("Q5", entity("Q5", "Person", P31=[link("Q5")]))
    for key, dates in [("a", a), ("b", b)]:
        qualifiers = {
            p: when(d if len(d) > 4 else d + "-01-01", 11 if len(d) > 4 else 9)
            for p, d in zip(("P580", "P582"), dates)
            if d
        }
        body.add(
            wd_party.LEADER,
            body.item,
            Claim(term(key, "Q5", "normal", **qualifiers)),
            holder,
            prop="P488",
        )
    x, y = body.offices[wd_party.LEADER].terms
    assert compare(x, y) == compare(y, x) == reason


def test_registry_and_generic_office_identity() -> None:
    data = candidates()
    assert len(data) == 197
    for q, org in wd_io.REGISTRY.items():
        assert data[q]["scope"] == org.scope
        assert org.roles().generic.keys() <= generic_positions()
    assert wd_party.ROLES.generic.keys() <= generic_positions()
    assert namespace("P1308", "fallback") == "wikidata-p1308"
    assert namespace("P39", "fallback") == "wikidata-p39"
    assert namespace("P108", "fallback") == "wikidata-org-role"


def test_corrected_dates_inside_a_fold_are_visible(tmp_path: Path) -> None:
    body = Body(company(), "Q183", wd_party.ROLES)
    holder = Item("Q5", entity("Q5", "Person", P31=[link("Q5")]))
    for key, end in [("seat", "2019-11-30"), ("source", "2019-12-01")]:
        claim = Claim(term(key, "Q5", P580=when("2014-12-01"), P582=when(end)))
        body.add(wd_party.LEADER, body.item, claim, holder, prop="P488")
    source = body.offices[wd_party.LEADER].terms[0]
    client = Mock()
    old = client.get_tenure.return_value
    old.id, old.person_id, old.position_id = 33, 1, 2
    stored = Mock(
        value="2019-12-01", key="Q100-source", namespace="wikidata-party-seat"
    )
    stored.rank.value = "web"
    old.facts = {"endDate": [stored]}
    job = Publisher(
        "wd_party", "party", "wikidata-party-seat", {}, alignments=wd_party.ALIGNMENTS
    )
    write = prepare_term(
        client, job, source, Mock(existing=1), Mock(existing=2), {}, body
    )
    assert write.existing == 33
    assert "conflicting endDate inside tenure 33" in body.issues[0][1]
    write_evidence(
        tmp_path,
        "de",
        Research({"Q100": body}),
        {"Q100": job},
        {"Q100-seat": 33, "Q100-source": 33},
        {},
    )
    assert (
        "conflict inside stored tenure" in (tmp_path / "reconciliation.csv").read_text()
    )
    assert len(list(tmp_path.glob("*.csv"))) == 6
