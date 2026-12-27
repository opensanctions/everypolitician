"""Turn the wording of a source into keys."""

import json
import re
import unicodedata
from hashlib import sha1

from normality import squash_spaces
from normality.cleaning import compose_nfc, remove_unsafe_chars

SLUG_LENGTH = 60


def clean(text: str) -> str:
    """Drop what can't be seen and tells no two wordings apart."""
    text = compose_nfc(remove_unsafe_chars(text)) or ""
    return squash_spaces(text.casefold())


def make_key(*parts: str | int | None) -> str:
    """Make the one key that stands for these parts, wherever wording needs a key.

    Use it for the records cadre remembers a wording by, and to group equal wordings.
    Accents, punctuation and word order still make a difference: a key that is too
    tolerant is a false match. A missing part is None, and keeps its place.

    cadre stores the keys, so a change here makes it forget every wording.
    """
    cleaned = [None if p is None else clean(str(p)) or None for p in parts]
    if not any(cleaned):
        raise ValueError(f"No text to make a key of: {parts!r}")
    digest = sha1(json.dumps(cleaned, ensure_ascii=False).encode()).hexdigest()[:16]
    # Only for people to read. Plain Python, as a new version of a transliteration
    # would change the keys.
    text = unicodedata.normalize("NFKD", " ".join(p for p in cleaned if p))
    words = re.findall(r"[a-z0-9]+", text.encode("ascii", "ignore").decode())
    slug = "-".join(words)[:SLUG_LENGTH].strip("-")
    return f"{slug}-{digest}" if slug else digest
