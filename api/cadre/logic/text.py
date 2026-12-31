"""Decisions over names and other text that carries a language."""

from collections.abc import Mapping, Sequence

from rigour.langs import LangStr
from rigour.names.pick import pick_lang_name

from cadre.exc import InvalidWrite


def pick_label(names: Sequence[LangStr], aliases: Sequence[LangStr]) -> str | None:
    """Pick the display label of a resource from its names, else its aliases.

    For a resource whose label column is empty. English wins, then untagged and
    multi-language names, then rigour's other preferred languages, then any; within
    them `pick_name` takes the most central spelling, so a name repeated by several
    facts weighs more. The pick does not depend on the order of the input.
    """
    for candidates in (names, aliases):
        picked = pick_lang_name(sorted(candidates, key=lambda n: (n, n.lang or "")))
        if picked is not None:
            return picked
    return None


def label_after_split(
    label: str | None,
    moved: Mapping[str, Sequence[LangStr]],
    kept: Mapping[str, Sequence[LangStr]],
) -> str | None:
    """Return the label of a resource from which records have moved away.

    A label that only a name or alias on the `moved` facts backs left with them, so
    one is picked from the facts `kept`. A label no fact backs was written by someone
    and stays, as does one that nothing can replace.
    """
    left, stayed = (
        {str(n) for n in [*facts.get("name", []), *facts.get("alias", [])]}
        for facts in (moved, kept)
    )
    if label not in left - stayed:
        return label
    return pick_label(kept.get("name", []), kept.get("alias", [])) or label


def require_label(facts: Mapping[str, Sequence[LangStr]], noun: str) -> str:
    """Pick the label of a resource that has none from its name and alias facts, or refuse.

    For the picking functions of resources that cannot exist without a label.
    """
    label = pick_label(facts.get("name", []), facts.get("alias", []))
    if label is None:
        msg = f"A {noun} needs a label, or a name or alias fact to pick one from"
        raise InvalidWrite(msg, loc=("body", "label"))
    return label
