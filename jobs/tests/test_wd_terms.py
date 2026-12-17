import pytest

from jobs.wd_terms.__main__ import term_date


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
