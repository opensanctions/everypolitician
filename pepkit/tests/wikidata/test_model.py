from decimal import Decimal
from typing import Any

import pytest

from pepkit.wikidata import Claim, Item, Snak


def test_statement_evidence() -> None:
    def reference(*urls: str) -> dict[str, Any]:
        return {"snaks": {"P854": [{"datavalue": {"value": url}} for url in urls]}}

    claim = Claim(
        {
            "id": "Q100$38CEBA46-75CF-4B46-9472-09D0E22057B3",
            "qualifiers": {
                "P768": [
                    {"datavalue": {"value": {"id": "Q123"}}},
                    {"snaktype": "somevalue"},
                    {"datavalue": {"value": {"id": "Q456"}}},
                ]
            },
            "references": [
                {"snaks": {"P854": [{"snaktype": "novalue"}]}},
                reference("ftp://example.org/file", "example.org", "https://"),
                reference("https://bad host/", "https://example.org/first#term"),
                reference("http://example.org/second"),
            ],
        }
    )
    assert claim.statement_id == "Q100$38CEBA46-75CF-4B46-9472-09D0E22057B3"
    assert list(claim.qualifier_qids("P768")) == ["Q123", "Q456"]
    assert list(claim.qualifier_qids("P4100")) == []
    assert claim.reference_url == "https://example.org/first#term"
    assert claim.reference_urls == [
        "https://example.org/first#term",
        "http://example.org/second",
    ]
    assert Claim({}).statement_id is None
    assert Claim({}).reference_url is None


def snak(value: Any) -> dict[str, Any]:
    return {"datavalue": {"value": value}}


@pytest.mark.parametrize(
    "data, read",
    [
        (snak({"id": "Q123"}), {"qid": "Q123"}),
        (snak({"id": "P39"}), {}),
        (snak("https://example.org"), {"text": "https://example.org"}),
        (
            snak({"language": "ru", "text": "Ленинград"}),
            {"monolingual": ("ru", "Ленинград")},
        ),
        (snak({"amount": "+120", "unit": "1"}), {"quantity": Decimal(120)}),
        (snak({"amount": "NaN"}), {}),
        ({"snaktype": "novalue"}, {"snaktype": "novalue"}),
    ],
    ids=[
        "item",
        "property link",
        "string",
        "monolingual",
        "quantity",
        "not a number",
        "no value",
    ],
)
def test_snak_reads_each_value_type(data: dict[str, Any], read: dict[str, Any]) -> None:
    value = Snak(data)
    expected = {
        "snaktype": "value",
        "qid": None,
        "text": None,
        "monolingual": None,
        "quantity": None,
    }
    assert {k: getattr(value, k) for k in expected} == expected | read


def test_item_ranks_and_metadata() -> None:
    def link(qid: str, rank: str) -> dict[str, Any]:
        return {"mainsnak": snak({"id": qid}), "rank": rank}

    item = Item(
        "Q1",
        {
            "id": "Q2",
            "lastrevid": 42,
            "descriptions": {"de": {"language": "de", "value": "Stadt"}},
            "claims": {
                "P31": [
                    link("Q3", "normal"),
                    link("Q4", "preferred"),
                    link("Q5", "deprecated"),
                ],
                "P17": [link("Q6", "normal"), link("Q7", "deprecated")],
            },
        },
    )
    assert [c.qid for c in item.claims("P31")] == ["Q3", "Q4", "Q5"]
    assert list(item.qids("P31")) == ["Q4"]
    assert list(item.qids("P17")) == ["Q6"]
    assert item.revision == 42
    assert item.revision_url == "https://www.wikidata.org/wiki/Q2?oldid=42"
    assert list(item.descriptions) == [("de", "Stadt")]
