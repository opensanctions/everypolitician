"""Collect legislative terms from Wikidata into the CSV cadre's calendars load from.

Each row is one term on the body that should carry it, ready for
`jobs.wd_terms.load`. Terms Wikidata files on a whole parliament go to its
houses instead, so that they meet the chambers cadre holds members of.
"""

import argparse
import csv
import os
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from httpx2 import Client
from pepkit import Cache
from pepkit.orgs import pick_label
from pepkit.refdata import refdata_root
from pepkit.sparql import SparqlClient, Value

CUTOFF = "1945"
PRECISION = {9: 4, 10: 7, 11: 10}

# Upper houses elected together with the lower house, which can take a
# parliament's terms. Other upper houses renew in part or on their own cycle,
# and a parliament's term would cut their members' tenures short.
TOGETHER = {
    "Q633872",  # Senate of the Republic (Italy)
    "Q2993611",  # Senate of Nigeria
    "Q855343",  # Senate of Spain
    "Q1466018",  # Senate of Romania
    "Q3955193",  # Senate of Puerto Rico
}

TERMS = """SELECT DISTINCT ?term WHERE {
  ?term wdt:P31/wdt:P279* wd:Q15238777 ; wdt:P13188 [] .
}"""

DETAILS = """SELECT ?term ?body ?start ?startPrecision ?end ?endPrecision WHERE {{
  VALUES ?term {{ {values} }}
  ?term wdt:P13188 ?body .
  OPTIONAL {{ ?term p:P580 ?s . ?s a wikibase:BestRank ;
    psv:P580 [ wikibase:timeValue ?start ; wikibase:timePrecision ?startPrecision ] }}
  OPTIONAL {{ ?term p:P582 ?e . ?e a wikibase:BestRank ;
    psv:P582 [ wikibase:timeValue ?end ; wikibase:timePrecision ?endPrecision ] }}
}}"""

HOUSES = """SELECT DISTINCT ?body ?house ?upper WHERE {{
  VALUES ?body {{ {values} }}
  ?body wdt:P527 ?house .
  ?house wdt:P31/wdt:P279* wd:Q10553309 .
  BIND(EXISTS {{ ?house wdt:P31/wdt:P279* wd:Q637846 }} AS ?upper)
}}"""

COLUMNS = ["body_qid", "body_label", "label", "start_date", "end_date", "source_url"]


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


def targets(body: str, houses: dict[str, dict[str, bool]]) -> list[str]:
    """Name the bodies that carry a term Wikidata files on `body`.

    A parliament with houses passes its terms to them, leaving out upper
    houses not in `TOGETHER`; any other body keeps its own.
    """
    if body not in houses:
        return [body]
    return sorted(h for h, upper in houses[body].items() if not upper or h in TOGETHER)


def labels(service: SparqlClient, keys: set[str], max_age: timedelta) -> dict[str, str]:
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
    return {q: pick_label(found[q])[1] for q in keys}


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
        for key in ("start", "end"):
            if value := when(row, key):
                term[key].add(value)
    # Several best-rank values: keep the widest span.
    return [
        {
            "body_qid": body,
            "term_qid": qid,
            "start_date": min(t["start"], default=""),
            "end_date": max(t["end"], default=""),
        }
        for (qid, body), t in seen.items()
    ]


def screen(service: SparqlClient, output: Path, max_age: timedelta) -> None:
    today = date.today().isoformat()
    terms = [
        t
        for t in collect(service, max_age)
        if t["end_date"] and CUTOFF <= t["start_date"] <= today[: len(t["start_date"])]
    ]
    houses: dict[str, dict[str, bool]] = defaultdict(dict)
    for row in service.batches(
        sorted({t["body_qid"] for t in terms}),
        lambda values: HOUSES.format(values=values),
        max_age,
    ):
        houses[row["body"].qid][row["house"].qid] = row["upper"].value == "true"
    # One start per month on a body, as cadre requires; a direct link wins
    # over one inherited from the parliament.
    rows: dict[tuple[str, str], dict[str, str]] = {}
    for t in sorted(terms, key=lambda t: (t["body_qid"] in houses, t["term_qid"])):
        for body in targets(t["body_qid"], houses):
            rows.setdefault((body, t["start_date"][:7]), {**t, "body_qid": body})
    names = labels(
        service,
        {r["body_qid"] for r in rows.values()} | {r["term_qid"] for r in rows.values()},
        max_age,
    )
    with (output / "terms.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, COLUMNS)
        writer.writeheader()
        for r in sorted(rows.values(), key=lambda r: (r["body_qid"], r["start_date"])):
            writer.writerow(
                {
                    "body_qid": r["body_qid"],
                    "body_label": names[r["body_qid"]],
                    "label": names[r["term_qid"]],
                    "start_date": r["start_date"],
                    "end_date": r["end_date"],
                    "source_url": f"https://www.wikidata.org/wiki/{r['term_qid']}",
                }
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    output = args.output or refdata_root()
    output.mkdir(parents=True, exist_ok=True)
    with (
        Cache(
            os.getenv("PEPKIT_DATABASE_URL") or "postgresql+psycopg:///pepkit"
        ) as cache,
        Client(timeout=80) as http,
    ):
        screen(
            SparqlClient(cache, http),
            output,
            timedelta(0) if args.refresh else timedelta(days=7),
        )
