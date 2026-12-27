"""Folding text into the words the reconcile index holds and its queries match."""

import re
from collections.abc import Mapping, Sequence
from string import ascii_lowercase

from rigour.text.normalize import Normalize, normalize
from rigour.text.scripts import is_latin
from rigour.text.translit import maybe_ascii

from cadre.shapes.reconcile import Match

FOLD = Normalize.CASEFOLD | Normalize.NAME
TOKEN = re.compile(r"[^a-z0-9]+")
# Folding would glue the parts of a type code: `government.head` has two words.
SEPARATORS = str.maketrans("._", "  ")
# A shorter token from another script is a transliteration fragment, such as a
# leftover letter, and as a prefix it would match nearly every name.
MIN_TRANSLITERATED = 3
# The weights of each part of a row's text, from strongest to weakest.
Weighted = Mapping[str, Sequence[str]]


def fold(text: str) -> list[str]:
    """Reduce text to the lower-case ASCII tokens the index holds and queries match.

    Only the scripts rigour transliterates reliably (Latin, Cyrillic, Greek,
    Armenian, Georgian, Hangul) become tokens; a word in any other script, such as
    Han or Arabic, folds to nothing rather than to syllables that match everything.
    A word not in Latin script also drops its tokens shorter than three characters,
    while a Latin word keeps them, so `Li` and initials stay searchable.
    """
    folded = normalize(text.translate(SEPARATORS), FOLD)
    if folded is None:
        return []
    tokens: list[str] = []
    for word in folded.split():
        found = TOKEN.split(maybe_ascii(word, drop=True).lower())
        least = 1 if is_latin(word) else MIN_TRANSLITERATED
        tokens.extend(t for t in found if len(t) >= least)
    return tokens


def tsquery(terms: Sequence[str], match: Match) -> str:
    """Build the query text: every term a prefix, combined by `match`."""
    joiner = " & " if match == Match.all else " | "
    return joiner.join(f"{term}:*" for term in dict.fromkeys(terms))


def weigh(parts: Weighted) -> dict[str, str]:
    """Place each word of a row's texts once, under the strongest weight it has."""
    words: dict[str, str] = {}
    for weight in sorted(parts, reverse=True):
        words |= {word: f"1{weight}" for text in parts[weight] for word in fold(text)}
    return words


def misspellings(word: str) -> set[str]:
    """List every word one edit away: a letter dropped, swapped, replaced or added."""
    cuts = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    return {
        *(a + b[1:] for a, b in cuts if b),
        *(a + b[1] + b[0] + b[2:] for a, b in cuts if len(b) > 1),
        *(a + c + b[1:] for a, b in cuts if b for c in ascii_lowercase),
        *(a + c + b for a, b in cuts for c in ascii_lowercase),
    } - {word}
