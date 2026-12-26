"""Choose whom to read about, and in which articles."""

import datetime
from collections.abc import Iterable
from zlib import crc32

from pepkit.wikidata import Item
from pepkit.wikipedia import Article, WikipediaClient

from jobs.wikipedia_extract.country import Country
from jobs.wikipedia_extract.seed import Candidate

# How far back offices are collected. Someone who died before then held none since.
MAX_YEARS_PAST = 50
# Without a death date: someone born earlier would have held office beyond the age of 90.
MAX_AGE = MAX_YEARS_PAST + 90


def in_scope(item: Item, today: datetime.date) -> bool:
    """Tell whether someone may have held office in the period, going by their item.

    Contradictory dates count by the latest, and someone without dates is in scope: the
    articles may tell.
    """
    for prop, years in (("P570", MAX_YEARS_PAST), ("P569", MAX_AGE)):
        times = [c.time for c in item.claims(prop) if c.rank != "deprecated"]
        known = [int(t[:4]) for t in times if t and t[:4].isdigit()]
        if known and len(known) == len(times) and max(known) < today.year - years:
            return False
    return True


def sample(people: Iterable[Candidate], limit: int) -> list[Candidate]:
    """Take people from each sweep entry in turn, so that a few show every kind.

    The choice is stable between runs, and a higher limit adds to it.
    """
    queues: dict[str, list[Candidate]] = {}
    for person in sorted(people, key=lambda p: crc32(p.key.encode())):
        for entry in person.entries:
            queues.setdefault(entry.name, []).append(person)
    chosen: dict[str, Candidate] = {}
    # Entries with few people go first, before others use those people up.
    order = sorted(queues.values(), key=len)
    while any(order) and len(chosen) < limit:
        for queue in order:
            while queue and queue[0].key in chosen:
                queue.pop(0)
            if queue and len(chosen) < limit:
                person = queue.pop(0)
                chosen[person.key] = person
    return list(chosen.values())


def read_articles(
    wiki: WikipediaClient, country: Country, person: Candidate, item: Item | None
) -> list[Article]:
    """Fetch a person's articles in the country's languages, in their order."""
    titles = {p.lang: p.title for p in reversed(person.pages)}
    if item is not None:
        links = item.data.get("sitelinks", {})
        for lang in country.languages:
            link = links.get(f"{lang.replace('-', '_')}wiki")
            if link:
                titles.setdefault(lang, link["title"])
    langs = dict.fromkeys([*country.languages, *titles])
    found = (wiki.fetch_article(la, titles[la]) for la in langs if la in titles)
    return [article for article in found if article is not None]
