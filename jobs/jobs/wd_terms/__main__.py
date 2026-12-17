"""List legislative terms on Wikidata as CSV, without publishing to cadre."""

import argparse
import csv
import os
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

from httpx2 import Client
from pepkit import Cache
from pepkit.orgs import pick_label
from pepkit.sparql import SparqlClient, Value

PRECISION = {9: 4, 10: 7, 11: 10}

TERMS = """SELECT DISTINCT ?term WHERE {
  ?term wdt:P31/wdt:P279* wd:Q15238777 ; wdt:P13188 [] .
}"""

DETAILS = """SELECT ?term ?body ?country ?start ?startPrecision ?end ?endPrecision
  ?previous ?next WHERE {{
  VALUES ?term {{ {values} }}
  ?term wdt:P13188 ?body .
  OPTIONAL {{ ?body wdt:P17/wdt:P297 ?country }}
  OPTIONAL {{ ?term p:P580 ?s . ?s a wikibase:BestRank ;
    psv:P580 [ wikibase:timeValue ?start ; wikibase:timePrecision ?startPrecision ] }}
  OPTIONAL {{ ?term p:P582 ?e . ?e a wikibase:BestRank ;
    psv:P582 [ wikibase:timeValue ?end ; wikibase:timePrecision ?endPrecision ] }}
  OPTIONAL {{ ?term wdt:P155 ?previous }}
  OPTIONAL {{ ?term wdt:P156 ?next }}
}}"""

# Chambers are often P527 parts of the national legislature; P194 also
# points at member positions on some countries, which are not bodies.
NATIONAL = """SELECT DISTINCT ?body ?country WHERE {
  ?state wdt:P31 wd:Q3624078 ; wdt:P297 ?country .
  FILTER NOT EXISTS { ?state wdt:P576 [] }
  { ?state wdt:P194 ?body } UNION { ?state wdt:P194/wdt:P527 ?body }
  FILTER NOT EXISTS { ?body wdt:P31/wdt:P279* wd:Q4164871 }
}"""

TERM_COLUMNS = [
    "body_qid",
    "body_label",
    "body_label_lang",
    "country",
    "term_qid",
    "label",
    "start_date",
    "end_date",
    "previous",
    "next",
    "source_url",
]
COVERAGE_COLUMNS = [
    "country",
    "body_qid",
    "body_label",
    "body_label_lang",
    "terms",
    "dated_start",
    "dated_end",
]


def term_date(value: str, precision: int) -> str:
    """Cut a Wikidata time to the year, month or day form cadre accepts.

    Returns an empty string for dates before the common era or coarser than
    a year, which a term cannot carry.
    """
    if value.startswith("-") or precision < 9:
        return ""
    return value[: PRECISION.get(precision, 10)]


def when(row: dict[str, Value], key: str) -> str:
    if key not in row:
        return ""
    return term_date(row[key].value, int(row[f"{key}Precision"].value))


def qids(row: dict[str, Value], key: str) -> set[str]:
    return {q} if key in row and (q := row[key].item_id) else set()


def labels(
    service: SparqlClient, keys: set[str], max_age: timedelta
) -> dict[str, tuple[str, str]]:
    found: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for row in service.batches(
        sorted(keys),
        lambda values: (
            f"SELECT ?item ?label WHERE {{ VALUES ?item {{ {values} }} "
            "?item rdfs:label ?label . }"
        ),
        max_age,
    ):
        found[row["item"].qid].append((row["label"].lang or "", row["label"].value))
    return {q: pick_label(found[q]) for q in keys}


def collect(service: SparqlClient, max_age: timedelta) -> list[dict[str, str]]:
    # A term linked to several bodies gets one row per body.
    seen: dict[tuple[str, str], dict[str, set[str]]] = defaultdict(
        lambda: defaultdict(set)
    )
    keys = sorted({row["term"].qid for row in service.select(TERMS, max_age)})
    for row in service.batches(
        keys, lambda values: DETAILS.format(values=values), max_age
    ):
        term = seen[row["term"].qid, row["body"].qid]
        term["previous"] |= qids(row, "previous")
        term["next"] |= qids(row, "next")
        if "country" in row:
            term["country"].add(row["country"].value.lower())
        for key in ("start", "end"):
            if value := when(row, key):
                term[key].add(value)
    # Several best-rank values: keep the widest span and the lowest code so
    # reruns produce the same rows.
    return [
        {
            "body_qid": body,
            "country": min(t["country"], default=""),
            "term_qid": qid,
            "start_date": min(t["start"], default=""),
            "end_date": max(t["end"], default=""),
            "previous": min(t["previous"], default=""),
            "next": min(t["next"], default=""),
            "source_url": f"https://www.wikidata.org/wiki/{qid}",
        }
        for (qid, body), t in seen.items()
    ]


def screen(service: SparqlClient, output: Path, max_age: timedelta) -> None:
    terms = collect(service, max_age)
    national: dict[str, set[str]] = defaultdict(set)
    for row in service.select(NATIONAL, max_age):
        national[row["body"].qid].add(row["country"].value.lower())
    bodies = {t["body_qid"] for t in terms} | set(national)
    names = labels(service, bodies | {t["term_qid"] for t in terms}, max_age)
    by_body: dict[str, list[dict[str, str]]] = defaultdict(list)
    for t in terms:
        by_body[t["body_qid"]].append(t)
        t["body_label_lang"], t["body_label"] = names[t["body_qid"]]
        t["label"] = names[t["term_qid"]][1]
    terms.sort(
        key=lambda t: (t["country"], t["body_qid"], t["start_date"], t["term_qid"])
    )
    with (output / "terms.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, TERM_COLUMNS)
        writer.writeheader()
        writer.writerows(terms)
    rows = []
    for body, countries in national.items():
        found = by_body[body]
        lang, name = names[body]
        rows.append(
            {
                "country": min(countries),
                "body_qid": body,
                "body_label": name,
                "body_label_lang": lang,
                "terms": len(found),
                "dated_start": sum(1 for t in found if t["start_date"]),
                "dated_end": sum(1 for t in found if t["end_date"]),
            }
        )
    rows.sort(key=lambda r: (r["country"], r["body_qid"]))
    with (output / "coverage.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, COVERAGE_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("data"))
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with (
        Cache(
            os.getenv("PEPKIT_DATABASE_URL") or "postgresql+psycopg:///pepkit"
        ) as cache,
        Client(timeout=80) as http,
    ):
        screen(
            SparqlClient(cache, http),
            args.output,
            timedelta(0) if args.refresh else timedelta(days=7),
        )
