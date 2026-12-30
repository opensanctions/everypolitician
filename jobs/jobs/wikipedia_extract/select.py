"""Choose whom to read about, and in which articles."""

from collections.abc import Iterable, Mapping
from datetime import date
from zlib import crc32

from pepkit.wikidata import Item
from pepkit.wikidata.people import long_gone
from pepkit.wikipedia import Article, WikipediaClient

from jobs.wikipedia_extract.country import Country
from jobs.wikipedia_extract.seed import Candidate

# How far back offices are collected, unless the country file says `since` when. Someone
# who died before then held none since.
MAX_YEARS_PAST = 50
# Without a death date: someone this old when the period begins held no office in it.
MAX_AGE = 90


def first_year(country: Country, today: date) -> int:
    """Return the year from which a country's offices are collected."""
    return country.since or today.year - MAX_YEARS_PAST


def in_scope(
    country: Country,
    people: Iterable[Candidate],
    items: Mapping[str, Item],
    today: date,
) -> list[Candidate]:
    """Leave out those who by Wikidata lived too early to hold an office that counts.

    Without an item, or dates on it, the articles may tell.
    """
    years = today.year - first_year(country, today)
    return [
        p
        for p in people
        if not p.qid
        or not long_gone(
            items[p.qid], today, after_death=years, after_birth=years + MAX_AGE
        )
    ]


def missing(country: Country, people: Iterable[Candidate]) -> dict[str, str]:
    """Return the expected people who are not among these."""
    found = {p.qid for p in people}
    return {qid: who for qid, who in country.expect.items() if qid not in found}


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
