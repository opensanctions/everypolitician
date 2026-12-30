"""Propose the web pages that may list the holders of a country's positions to cadre."""

import argparse
import csv
import logging
import os
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import batched
from pathlib import Path
from typing import Any, TextIO
from urllib.parse import urlsplit

from cadet import CadreClient, Conflict, Position
from pepkit.cadre.offices import Offices, load_offices, select_offices
from pepkit.cadre.report import csv_stream
from pepkit.cadre.session import session
from pepkit.cadre.territories import areas_for, country_root
from pepkit.wikidata import Claim, Item, SparqlClient, WikidataClient
from pepkit.wikidata.tenures import holders_for
from pepkit.wikipedia import Article, WikipediaClient
from rigour.urls import clean_url

log = logging.getLogger("jobs.wd_pages")

BATCH = 200
# A page that several holders cite is about the office. One that a single holder cites
# is mostly about that person.
MIN_HOLDERS = 2
# Properties of an office whose value is a page about it.
PAGE_PROPS = ("P856", "P973")
# Sites whose pages are never a source on an office: Wikimedia's own, copies of other
# pages, and searches.
SKIPPED_HOSTS = (
    "wikipedia.org",
    "wikidata.org",
    "wikimedia.org",
    "wikisource.org",
    "wikiquote.org",
    "wikinews.org",
    "mediawiki.org",
    "toolforge.org",
    "wmflabs.org",
    "archive.org",
    "archive.today",
    "archive.ph",
    "archive.is",
    "webcitation.org",
    "google.com",
    "bing.com",
    "duckduckgo.com",
)
COLUMNS = [
    "position_id",
    "position_qid",
    "position",
    "url",
    "method",
    "holders",
    "decision",
    "page_status",
]
Row = dict[str, Any]
# The URLs that holders cite for an office, by its QID, with the holders citing each.
Cited = dict[str, dict[str, set[str]]]


@dataclass(frozen=True)
class Candidate:
    """A URL that may describe an office. `holders` counts those who cite it."""

    url: str
    method: str
    holders: int = 0


def page_url(value: str | None) -> str | None:
    """Return a URL as cadre should hold it, or None if it can't be a position page."""
    url = clean_url(value or "")
    if url is None:
        return None
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https"):
        return None
    if any(host == h or host.endswith(f".{h}") for h in SKIPPED_HOSTS):
        return None
    return parts._replace(fragment="").geturl()


def _statements(item: Item) -> Iterator[Claim]:
    for prop in item.data["claims"]:
        yield from (c for c in item.claims(prop) if c.rank != "deprecated")


def candidates(
    item: Item, cited: dict[str, set[str]], articles: Iterable[Article]
) -> list[Candidate]:
    """List the pages that may describe an office, each once, best evidence first.

    They come from what the office's item states, from what several of its holders
    cite for holding it, and from the external links of its Wikipedia articles.
    """
    found: list[tuple[str | None, str]] = [
        (c.text, f"wikidata {prop}")
        for prop in PAGE_PROPS
        for c in item.claims(prop)
        if c.rank != "deprecated"
    ]
    found += [
        (url, "wikidata reference")
        for claim in _statements(item)
        for url in claim.reference_urls
    ]
    shared: dict[str, set[str]] = defaultdict(set)
    for raw, holders in cited.items():
        if (url := page_url(raw)) is not None:
            shared[url] |= holders
    found += [
        (url, "wikidata P39 references")
        for url, holders in sorted(shared.items(), key=lambda i: (-len(i[1]), i[0]))
        if len(holders) >= MIN_HOLDERS
    ]
    found += [
        (url, f"wikipedia {article.lang}")
        for article in articles
        for url in article.external_links
    ]
    chosen: dict[str, Candidate] = {}
    for value, method in found:
        if (url := page_url(value)) is not None:
            chosen.setdefault(url, Candidate(url, method, len(shared.get(url, ()))))
    return list(chosen.values())


def cited_by_holders(holders: Iterable[Item], offices: set[str]) -> Cited:
    """Collect what people cite for holding any of the offices."""
    cited: Cited = defaultdict(lambda: defaultdict(set))
    for holder in holders:
        for claim in holder.claims("P39"):
            if claim.rank != "deprecated" and claim.qid in offices:
                for url in claim.reference_urls:
                    cited[claim.qid][url].add(holder.qid)
    return cited


def read_articles(wiki: WikipediaClient, item: Item, langs: list[str]) -> list[Article]:
    """Fetch the articles about an office in the editions asked for."""
    links = item.data.get("sitelinks", {})
    titles = ((la, links.get(f"{la.replace('-', '_')}wiki")) for la in langs)
    found = (wiki.fetch_article(la, link["title"]) for la, link in titles if link)
    return [article for article in found if article is not None]


def propose(
    client: CadreClient, position: Position, found: list[Candidate], write: bool
) -> Iterator[Row]:
    """Add the pages the position lacks, with a row for each candidate.

    A page cadre has in any status is left alone, so a rejected one stays rejected.
    """
    known = {p.url: p.status for p in client.position_pages(position.id)}
    for candidate in found:
        row = {
            "url": candidate.url,
            "method": candidate.method,
            "holders": candidate.holders or "",
            "decision": "known" if candidate.url in known else "add",
            "page_status": known.get(candidate.url, ""),
        }
        if write and candidate.url not in known:
            page = {"url": candidate.url, "method": candidate.method}
            try:
                client.post(f"positions/{position.id}/pages", page)
            except Conflict:
                row["decision"] = "known"
        yield row


def run(
    client: CadreClient,
    wd: WikidataClient,
    service: SparqlClient,
    wiki: WikipediaClient,
    positions: list[Position],
    langs: list[str],
    write: bool,
    out: TextIO,
) -> Counter[str]:
    """Propose pages for the positions, reporting each candidate."""
    report = csv.DictWriter(out, COLUMNS)
    report.writeheader()
    counts: Counter[str] = Counter()
    offices: Offices = load_offices(wd, positions)
    canonical = {q: i.qid for q, i in offices.items.items()}
    keys = set(canonical) | set(canonical.values())
    people = sorted(holders_for(wd, service, keys))
    log.info("%d offices, %d possible holders", len(offices.items), len(people))
    cited: Cited = defaultdict(lambda: defaultdict(set))
    for batch in batched(people, BATCH):
        found = cited_by_holders(wd.fetch_items(batch).values(), keys)
        for qid, urls in found.items():
            for url, holders in urls.items():
                cited[canonical.get(qid, qid)][url] |= holders
    for item in offices.items.values():
        position = offices.positions[item.qid]
        articles = read_articles(wiki, item, langs)
        pages = candidates(item, cited.get(item.qid, {}), articles)
        counts["positions"] += 1
        counts["positions with candidates"] += bool(pages)
        for row in propose(client, position, pages, write):
            counts[f"pages {row['decision']}"] += 1
            counts[row["method"]] += 1
            report.writerow(
                {
                    "position_id": position.id,
                    "position_qid": item.qid,
                    "position": position.label,
                    **row,
                }
            )
        out.flush()
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("country", type=str.lower, help="Country code, such as mt")
    parser.add_argument("--lang", default="en", help="Wikipedia editions, as de,en")
    parser.add_argument("--limit", type=int, help="Read at most this many positions")
    parser.add_argument("--refresh", action="store_true", help="Refetch Wikidata")
    parser.add_argument("--write", action="store_true", help="Write to cadre")
    parser.add_argument("--output", type=Path, help="CSV report, stdout by default")
    args = parser.parse_args()
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required to inspect cadre")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    root = country_root(args.country)
    langs = [la.strip().lower() for la in args.lang.split(",") if la.strip()]
    with session(args.refresh) as api:
        areas = {t.id for t in areas_for(root, api.territories).values()}
        positions = select_offices(api.client, areas)[: args.limit]
        wiki = WikipediaClient(api.wd.cache, api.wd.http)
        with csv_stream(args.output) as stream:
            counts = run(
                api.client,
                api.wd,
                api.service,
                wiki,
                positions,
                langs,
                args.write,
                stream,
            )
        log.info("%s: %s", args.country, dict(counts))
