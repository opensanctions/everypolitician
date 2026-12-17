from typing import Any

from pepkit.wikidata import Claim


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
    assert Claim({}).statement_id is None
    assert Claim({}).reference_url is None
