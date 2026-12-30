"""Find a country's office holders in Wikipedia and extract what it says about them."""

import argparse
import csv
import datetime
import logging
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any, TextIO

from httpx2 import Client
from pepkit import Cache
from pepkit.llm import Failure, Inference, Pending
from pepkit.wikidata import WikidataClient
from pepkit.wikipedia import Article, WikipediaClient

from jobs.wikipedia_extract.country import CategoryEntry, Country, load
from jobs.wikipedia_extract.extract import (
    DEFAULT_MODEL,
    JOINED,
    Extraction,
    Finding,
    Stated,
    Tenure,
    check_names,
    check_stated,
    check_tenures,
    extract,
    extraction,
    is_past,
    note_waiting,
)
from jobs.wikipedia_extract.seed import Candidate, Yield, plain_name, seed, yields
from jobs.wikipedia_extract.select import (
    first_year,
    in_scope,
    missing,
    read_articles,
    sample,
)

log = logging.getLogger("jobs.wikipedia_extract")


def write_seeds(path: Path, rows: list[Yield]) -> None:
    """Report what each sweep entry brought in."""
    with path.open("w", encoding="utf-8", newline="") as fh:
        out = csv.writer(fh)
        out.writerow(
            [
                "lang",
                "entry",
                "depth",
                "hint",
                "pages",
                "people",
                "only_here",
                "unlinked",
            ]
        )
        for row in rows:
            entry = row.entry
            depth = entry.depth if isinstance(entry, CategoryEntry) else "links"
            out.writerow(
                [
                    entry.lang,
                    entry.name,
                    depth,
                    entry.hint or "",
                    row.pages,
                    row.people,
                    row.only_here,
                    row.unlinked,
                ]
            )


def write_people(path: Path, people: list[Candidate]) -> None:
    """Report who was found, and through which entries."""
    with path.open("w", encoding="utf-8", newline="") as fh:
        out = csv.writer(fh)
        out.writerow(["key", "name", "hints", "entries", "url"])
        for person in people:
            page = person.pages[0]
            title = page.title.replace(" ", "_")
            out.writerow(
                [
                    person.key,
                    plain_name(page.title),
                    " | ".join(person.hints),
                    " | ".join(e.name for e in person.entries),
                    f"https://{page.lang}.wikipedia.org/wiki/{title}",
                ]
            )


FACTS = ["key", "person", "property", "value", "lang", "problem", "quote", "url"]
TENURES = [
    "key",
    "person",
    "title",
    "territory",
    "body",
    "body_type",
    "body_territory",
    "constituency",
    "start",
    "end",
    "status",
    "acting",
    "problem",
    "quote",
    "url",
]


class Reports:
    """Write the facts as they arrive, and keep the tenures to write them in one order.

    What was rejected is reported too, with the reason.
    """

    def __init__(self, facts: TextIO, country: Country) -> None:
        self.country = country
        self.today = datetime.datetime.now(datetime.UTC).date()
        self.facts = csv.DictWriter(facts, FACTS)
        self.facts.writeheader()
        self.tenures: list[tuple[dict[str, str], Tenure]] = []
        # Values by kind, and rejected ones by kind and problem.
        self.counts: Counter[str] = Counter()

    def add(
        self, person: Candidate, articles: list[Article], output: Extraction
    ) -> None:
        who = {"key": person.key, "person": plain_name(articles[0].title)}
        left_out = None
        if not output.is_person:
            left_out = "not a person"
        elif is_past(output, first_year(self.country, self.today)):
            left_out = "out of scope"
        if left_out:
            self.counts[left_out] += 1
            url = articles[0].revision_url
            self.facts.writerow({**who, "problem": left_out, "url": url})
            return
        for name in check_names(output.names, articles):
            row = {**who, "property": "name", **name.value.model_dump()}
            self.facts.writerow(row | self._judge("name", name, []))
        stated: dict[str, Sequence[Stated]] = {
            "gender": [output.gender] if output.gender else [],
            "birthDate": output.birth_date,
            "deathDate": output.death_date,
            "birthPlace": output.birth_place,
            "citizenship": output.citizenship,
            "country": output.country,
        }
        for prop, values in stated.items():
            for fact in check_stated(values, articles):
                row = {**who, "property": prop, "value": fact.value.value}
                judged = self._judge(prop, fact, fact.value.quotes)
                self.facts.writerow(row | judged)
        for tenure in check_tenures(output.tenures, articles, self.country, self.today):
            judged = self._judge("tenure", tenure, tenure.value.quotes)
            self.tenures.append((who | judged, tenure.value))

    def write_tenures(self, path: Path) -> None:
        # One order for every run, whichever answers came first.
        rows = sorted(self.tenures, key=lambda row: row[0]["key"])
        with path.open("w", encoding="utf-8", newline="") as fh:
            out = csv.DictWriter(fh, TENURES)
            out.writeheader()
            for who, tenure in rows:
                row = who | tenure.model_dump(exclude={"quotes", "body"})
                if body := tenure.body:
                    row |= {
                        "body": body.name,
                        "body_type": body.type,
                        "body_territory": body.territory,
                    }
                out.writerow(row)

    def _judge(
        self, kind: str, found: Finding[Any], quotes: list[str]
    ) -> dict[str, str]:
        self.counts[f"{kind}: {found.problem}" if found.problem else kind] += 1
        return {
            "problem": found.problem or "",
            "quote": JOINED.join(quotes),
            "url": found.source.revision_url if found.source else "",
        }


def run_extract(
    country: Country,
    wiki: WikipediaClient,
    wd: WikidataClient,
    llm: Inference,
    people: list[Candidate],
    model: str,
    output: Path,
) -> None:
    """Read these people's articles and report what they say."""
    items = wd.fetch_items({p.qid for p in people if p.qid})
    read: dict[str, tuple[Candidate, list[Article]]] = {}
    for person in people:
        item = items.get(person.qid) if person.qid else None
        articles = read_articles(wiki, country, person, item)
        if articles:
            read[person.key] = person, articles
        else:
            log.warning("No article left for %s", person.key)
    with (output / "facts.csv").open("w", encoding="utf-8", newline="") as facts:
        reports = Reports(facts, country)
        waiting: list[str] = []
        for answer in extract(llm, extraction(model), country, read.values()):
            if isinstance(answer, Pending):
                waiting.append(answer.id)
            elif isinstance(answer, Failure):
                log.error("No answer about %s: %s", answer.id, answer.error)
            else:
                reports.add(*read[answer.id], answer.output)
    reports.write_tenures(output / "tenures.csv")
    note_waiting(output, waiting)
    for kind, count in sorted(reports.counts.items()):
        log.info("%5d %s", count, kind)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("country", help="Territory code of a country file")
    parser.add_argument(
        "--output", type=Path, required=True, help="Directory for the CSV reports"
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="People to read about, across all sweep entries; 0 only lists them",
    )
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument(
        "--batch",
        action="store_true",
        help="Ask at half price, and collect the answers by running again later",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    country = load(args.country)
    args.output.mkdir(parents=True, exist_ok=True)
    today = datetime.datetime.now(datetime.UTC).date()
    with (
        Cache() as cache,
        Client(timeout=80) as http,
        Inference(cache, batch=args.batch) as llm,
    ):
        wiki = WikipediaClient(cache, http)
        wd = WikidataClient(cache, http)
        people = seed(country, wiki, wd)
        write_seeds(args.output / "seeds.csv", yields(country, wiki, people))
        write_people(args.output / "people.csv", people)
        items = wd.fetch_items({p.qid for p in people if p.qid})
        current = in_scope(country, people, items, today)
        for qid, who in missing(country, current).items():
            log.warning("Expected but not found, or out of scope: %s, %s", qid, who)
        log.info(
            "%s: %d people, %d of them in scope; see %s",
            country.code,
            len(people),
            len(current),
            args.output,
        )
        if args.limit:
            chosen = sample(current, args.limit)
            run_extract(country, wiki, wd, llm, chosen, args.model, args.output)


if __name__ == "__main__":
    main()
