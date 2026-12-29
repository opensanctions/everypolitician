"""Find the people a country's sweep entries lead to."""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from pepkit.wikidata import WikidataClient
from pepkit.wikidata.people import is_human
from pepkit.wikipedia import Page, WikipediaClient

from jobs.wikipedia_extract.country import CategoryEntry, Country, Entry

BRACKETS = re.compile(r"\s*[(（][^()（）]*[)）]")


def plain_name(text: str) -> str:
    """Take the brackets out of a name, such as `(politician)` in a page title."""
    return " ".join(BRACKETS.sub(" ", text).split())


@dataclass
class Candidate:
    """Someone to read about, and the entries that led to them."""

    # Without an item, only the article can tell whether this is a person.
    qid: str | None
    pages: list[Page] = field(default_factory=list)
    entries: list[Entry] = field(default_factory=list)

    @property
    def key(self) -> str:
        """Name the person by item or, without one, by a page id, which outlasts a title."""
        if self.qid is not None:
            return self.qid
        return f"{self.pages[0].lang}-{self.pages[0].page_id}"

    @property
    def hints(self) -> list[str]:
        """What their entries suggest about them."""
        return list(dict.fromkeys(e.hint for e in self.entries if e.hint))


@dataclass
class Yield:
    """What one entry brought in, to judge whether it earns its place."""

    entry: Entry
    pages: int
    people: int
    # People no other entry leads to.
    only_here: int
    # Articles without an item, which may not be about people.
    unlinked: int


def read_entry(wiki: WikipediaClient, country: Country, entry: Entry) -> list[Page]:
    if isinstance(entry, CategoryEntry):
        ignored = country.ignore.categories.get(entry.lang, [])
        return wiki.category(
            entry.lang, entry.category, entry.depth, entry.exclude, ignored
        )
    return wiki.links(entry.lang, entry.article)


def seed(
    country: Country, wiki: WikipediaClient, wd: WikidataClient
) -> list[Candidate]:
    """List the people the sweep leads to, once each, in the order they were found.

    Articles whose item is not a human are dropped. One without an item is kept.
    """
    for lang, names in country.ignore.categories.items():
        for name in names:
            # Only for its warning about a category that is empty or missing.
            wiki.category(lang, name)
    pages = [(entry, read_entry(wiki, country, entry)) for entry in country.sweep]
    items = wd.fetch_items({p.qid for _, found in pages for p in found if p.qid})
    people: dict[str, Candidate] = {}
    for entry, found in pages:
        for page in found:
            item = items.get(page.qid) if page.qid else None
            if item is not None and not is_human(item):
                continue
            # Items that were merged come back under the one that remains.
            new = Candidate(item.qid if item else None, [page])
            if new.qid in country.ignore.people:
                continue
            person = people.setdefault(new.key, new)
            if page not in person.pages:
                person.pages.append(page)
            if entry not in person.entries:
                person.entries.append(entry)
    return list(people.values())


def yields(
    country: Country, wiki: WikipediaClient, people: Iterable[Candidate]
) -> list[Yield]:
    """Measure each entry of the sweep against the others."""
    people = list(people)
    result = []
    for entry in country.sweep:
        led = [p for p in people if entry in p.entries]
        known = [p for p in led if p.qid]
        result.append(
            Yield(
                entry,
                pages=len(read_entry(wiki, country, entry)),
                people=len(known),
                only_here=sum(len(p.entries) == 1 for p in known),
                unlinked=len(led) - len(known),
            )
        )
    return result
