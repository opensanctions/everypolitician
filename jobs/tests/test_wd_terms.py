import pytest

from jobs.wd_terms.__main__ import targets, term_date


@pytest.mark.parametrize(
    ("value", "precision", "expected"),
    [
        ("2021-10-26T00:00:00Z", 11, "2021-10-26"),
        ("2021-10-01T00:00:00Z", 10, "2021-10"),
        ("2021-01-01T00:00:00Z", 9, "2021"),
        ("2021-10-26T14:00:00Z", 12, "2021-10-26"),
        ("1990-01-01T00:00:00Z", 8, ""),
        ("-0050-01-01T00:00:00Z", 9, ""),
    ],
)
def test_term_date_keeps_the_stated_precision(
    value: str, precision: int, expected: str
) -> None:
    assert term_date(value, precision) == expected


HOUSES = {
    "Q11268": {"Q11701": False, "Q66096": True},
    "Q1117578": {"Q841424": False, "Q633872": True},
}


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        pytest.param("Q154797", ["Q154797"], id="body without houses keeps its terms"),
        pytest.param("Q11268", ["Q11701"], id="upper house on its own cycle"),
        pytest.param(
            "Q1117578", ["Q633872", "Q841424"], id="upper house elected together"
        ),
    ],
)
def test_parliament_terms_go_to_its_houses(body: str, expected: list[str]) -> None:
    assert targets(body, HOUSES) == expected
