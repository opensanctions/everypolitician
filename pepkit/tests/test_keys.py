"""A key stands for wording, and cadre keeps it for good."""

import pytest

from pepkit.keys import make_key

BASE = make_key(340, None, "Ministru tal-Ġustizzja")


@pytest.mark.parametrize(
    "title",
    [
        "MINISTRU TAL-ĠUSTIZZJA",
        "  Ministru\u00a0tal-Ġustizzja\n",
        "Ministru tal-\u200bĠustizzja",
        "Ministru tal-G\u0307ustizzja",
    ],
    ids=["case", "spaces", "invisible", "composed-letter"],
)
def test_wordings_that_look_the_same_share_a_key(title: str) -> None:
    assert make_key(340, None, title) == BASE


@pytest.mark.parametrize(
    "parts",
    [
        (340, None, "Ministru tal-Gustizzja"),
        (340, None, "Ministru tal Ġustizzja"),
        (340, None, "tal-Ġustizzja Ministru"),
        (341, None, "Ministru tal-Ġustizzja"),
        (340, "Ministru tal-Ġustizzja", None),
        (340, "Ministru", "tal-Ġustizzja"),
        (340, "Ministru tal-Ġustizzja"),
    ],
    ids=["accent", "punctuation", "order", "part", "place", "split", "fewer"],
)
def test_any_other_difference_makes_another_key(
    parts: tuple[str | int | None, ...],
) -> None:
    assert make_key(*parts) != BASE


@pytest.mark.parametrize(
    "parts, key",
    [
        (
            (340, None, "Ministru tal-Ġustizzja"),
            "340-ministru-tal-gustizzja-8d35db5936eec6ff",
        ),
        ((1, "司法部", "部长"), "1-f1b07dbc920cbab0"),
        (
            (5, "x" * 100),
            "5-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx-163d481e64b2f455",
        ),
    ],
    ids=["readable", "other-script", "long"],
)
def test_keys_never_change(parts: tuple[str | int | None, ...], key: str) -> None:
    """cadre holds records under these keys."""
    assert make_key(*parts) == key


def test_a_key_needs_text() -> None:
    with pytest.raises(ValueError, match="No text"):
        make_key(None, " ")
