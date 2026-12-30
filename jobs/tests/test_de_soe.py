import csv
from collections import Counter

import pytest
from rigour.ids.wikidata import is_qid

from jobs.de_soe.reconcile import QUOTAS, REGISTER, Row, pilot, stratum, summary, terms


@pytest.fixture
def rows() -> list[Row]:
    with REGISTER.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def test_source_coverage(rows: list[Row]) -> None:
    assert len({r["id"] for r in rows}) == len(rows)
    references = Counter(
        (ref.split(":")[0], int(ref.split(":r")[1]))
        for row in rows
        for ref in row["sources"].split("|")
    )
    expected = {"A25": 476, "F25": 14, "B24": 469}
    assert references == Counter(
        (source, number)
        for source, count in expected.items()
        for number in range(1, count + 1)
    )
    by_id = {r["id"]: r for r in rows}
    assert "A25:p13:r317" in by_id["A312"]["sources"]
    assert "Bund (ERP-SV)" in by_id["A244"]["shareholders"].split("|")
    assert "Euro Cargo Rail SAS" in by_id["A026"]["aliases"].split("|")
    assert by_id["B315"]["country"] == "DK"
    assert by_id["B316"]["country"] == "NO"
    assert {"Bundesdruckerei Gruppe GmbH", "Bundesdruckerei GmbH"} <= {
        row["name"] for row in rows
    }


def test_pilot(rows: list[Row]) -> None:
    sample = pilot(rows)
    assert sample == pilot(rows[::-1])
    assert Counter(map(stratum, sample)) == QUOTAS
    assert stratum(next(r for r in rows if r["id"] == "F14")) == "federal_body"
    assert {r["id"] for r in sample} == {
        r["id"] for r in rows if r["match_status"] != "unchecked"
    }
    qids = [r["qid"] for r in rows if r["qid"]]
    assert len(qids) == len(set(qids))
    assert all(is_qid(qid) for qid in qids)
    for r in sample:
        assert r["match_evidence"]
        assert bool(r["qid"]) == (r["match_status"] == "matched")
        assert bool(r["candidate_qids"]) == (r["match_status"] == "review")
    assert summary(rows)["matched"] == len(qids)
    assert summary(rows)["weighted_percent"] == 31.8
    sample[0]["match_status"] = "unchecked"
    with pytest.raises(ValueError, match="Incomplete pilot"):
        summary(rows)


def test_search_variants() -> None:
    assert terms(
        {"name": "DB Regio Stuttgart GmbH", "aliases": "SWEG Bahn Stuttgart GmbH"}
    ) == [
        "DB Regio Stuttgart GmbH",
        "DB Regio Stuttgart",
        "SWEG Bahn Stuttgart GmbH",
        "SWEG Bahn Stuttgart",
    ]
    assert "KfW Capital" in terms({"name": "KfW Capital GmbH & Co. KG", "aliases": ""})
