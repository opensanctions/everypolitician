"""Choose names and languages that cadre accepts."""

from collections.abc import Iterable, Iterator

from followthemoney.types import registry

from pepkit.wikidata.model import Item


def languages(values: Iterable[tuple[str, str]]) -> Iterator[tuple[str, str]]:
    """Keep multilingual text in the language codes accepted by cadre."""
    for language, value in values:
        if (lang := registry.language.clean(language)) is not None:
            yield lang, value


def label(item: Item) -> str:
    """Return the item's display label, or an empty string."""
    return pick_label(item.labels)[1]


def pick_label(values: Iterable[tuple[str, str]]) -> tuple[str, str]:
    """Choose one display label and its cadre language code.

    Use this where a label goes out alongside its language, such as a CSV row
    built from SPARQL `rdfs:label` bindings. Returns empty strings when no
    label is in a language cadre accepts.
    """
    names: dict[str, str] = {}
    for lang, value in languages(values):
        # Several Wikidata codes can clean to one cadre language, such as zh
        # and zh-hans; the smallest spelling wins so input order doesn't matter.
        names[lang] = min(value, names.get(lang, value))
    for lang in ("eng", "mul"):
        if names.get(lang):
            return lang, names[lang]
    return min(((v, k) for k, v in names.items()), default=("", ""))[::-1]
