import pytest

from pepkit.wikidata import pick_label


@pytest.mark.parametrize(
    "values, picked",
    [
        (
            [("de", "Berlin"), ("en", "Berlin, Germany"), ("mul", "Berlin")],
            ("eng", "Berlin, Germany"),
        ),
        ([("de", "Köln"), ("mul", "Cologne")], ("mul", "Cologne")),
        ([("fr", "Cologne"), ("de", "Köln")], ("fra", "Cologne")),
        ([("zh-hans", "北京市"), ("zh", "北京")], ("zho", "北京")),
        ([("zh", "北京"), ("zh-hans", "北京市")], ("zho", "北京")),
        ([("zz", "Unknown")], ("", "")),
        ([], ("", "")),
    ],
    ids=[
        "english first",
        "multilingual next",
        "smallest label otherwise",
        "merged codes",
        "merged codes reversed",
        "unsupported language",
        "no labels",
    ],
)
def test_pick_label_prefers_english_then_multilingual(
    values: list[tuple[str, str]], picked: tuple[str, str]
) -> None:
    assert pick_label(values) == picked
