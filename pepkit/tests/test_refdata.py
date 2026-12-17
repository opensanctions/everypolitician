from pathlib import Path

import pytest

from pepkit.refdata import ENV, MissingRefData, refdata_path, refdata_root


def test_root_defaults_to_the_monorepo_data(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ENV, raising=False)
    assert refdata_root() == Path(__file__).parents[2] / "data"
    assert refdata_path("generic_positions.csv").is_file()


def test_root_follows_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "terms.csv").write_text("body_qid\n")
    monkeypatch.setenv(ENV, str(tmp_path))
    assert refdata_path("terms.csv") == tmp_path / "terms.csv"


@pytest.mark.parametrize(
    "parts, error",
    [
        (("missing.csv",), MissingRefData),
        (("..", "README.md"), ValueError),
        (("/etc/passwd",), ValueError),
    ],
    ids=["missing file", "parent escape", "absolute path"],
)
def test_paths_must_exist_inside_the_root(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    parts: tuple[str, ...],
    error: type[Exception],
) -> None:
    monkeypatch.setenv(ENV, str(tmp_path))
    with pytest.raises(error):
        refdata_path(*parts)


def test_missing_root_names_the_variable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(ENV, str(tmp_path / "absent"))
    with pytest.raises(MissingRefData, match=ENV):
        refdata_root()
