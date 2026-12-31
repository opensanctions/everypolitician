import pytest

from pepkit.cadre.client import refuse_production


@pytest.mark.parametrize(
    ("url", "refused"),
    [
        (None, True),
        ("", True),
        ("https://api.everypolitician.org/", True),
        ("https://api.test.everypolitician.org", False),
        ("http://localhost:8000", False),
    ],
)
def test_refuse_production_stops_only_jobs_aimed_at_it(
    monkeypatch: pytest.MonkeyPatch, url: str | None, refused: bool
) -> None:
    monkeypatch.delenv("CADRE_API_URL", raising=False)
    if url is not None:
        monkeypatch.setenv("CADRE_API_URL", url)
    if refused:
        with pytest.raises(SystemExit, match="wrong QIDs"):
            refuse_production("wrong QIDs")
    else:
        refuse_production("wrong QIDs")
