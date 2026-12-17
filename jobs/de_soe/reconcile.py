"""Find Wikidata candidates for manual review of the BMF register."""

import argparse
import csv
import json
import re
from collections import Counter
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

from httpx2 import Client
from pepkit.cache import Cache
from pepkit.requests import request
from pepkit.wikidata import API, Item, WikidataClient

REGISTER = Path(__file__).parent / "data/entities.csv"
QUOTAS = {
    "direct": 15,
    "Deutsche Bahn": 10,
    "Uniper": 10,
    "other": 15,
    "federal_body": 10,
}
Row = dict[str, str]


def stratum(row: Row) -> str:
    if row["category"] == "federal_body":
        return "federal_body"
    if row["direct"] == "1":
        return "direct"
    return row["group"]


def pilot(rows: list[Row]) -> list[Row]:
    def rank(row: Row) -> bytes:
        return sha256(("bmf-2:" + row["id"]).encode()).digest()

    return [
        row
        for group, size in QUOTAS.items()
        for row in sorted((r for r in rows if stratum(r) == group), key=rank)[:size]
    ]


LEGAL_FORM = re.compile(
    r"[, ]+(?:g?gmbh(?: & co\.? kg)?|mbh|aktiengesellschaft|ag|eg|ab|as|llc|"
    r"corporation|limited|ltda?\.?|(?:co\., )?ltd\.?|kft\.|sp\.zo\.o\.|"
    r"s\.r\.o\.|[nb]\.v\.|s\.p\.a\.|s\.a\.u\.)$",
    re.IGNORECASE,
)


def terms(row: Row) -> list[str]:
    queries = []
    for name in [row["name"], *row["aliases"].split("|")]:
        if not name:
            continue
        queries.append(name)
        base = re.sub(r" (?:i\.L\.|\([^()]+\))$", "", name).rstrip(" -")
        base = re.sub(r" eG, [^,]+$", "", base)
        short = LEGAL_FORM.sub("", base)
        if len(short) > 3:
            queries.append(short)
    return list(dict.fromkeys(q for q in queries if q))


def search(client: WikidataClient, query: str, language: str) -> list[str]:
    params = {
        "action": "wbsearchentities",
        "search": query,
        "language": language,
        "uselang": language,
        "type": "item",
        "format": "json",
        "limit": "5",
        "maxlag": "5",
    }
    key = json.dumps(params, sort_keys=True)
    data = client.cache.get_query(API, key, timedelta(days=7))
    if data is None:

        def parse(result: dict[str, Any]) -> dict[str, Any]:
            if not isinstance(result.get("search"), list):
                raise TypeError(f"Unexpected Wikidata response for {query}")
            return result

        data = request(client.cache, client.http, API, params, parse)
        client.cache.put_query(API, key, data)
    return [hit["id"] for hit in data["search"]]


def describe(item: Item) -> dict[str, Any]:
    return {
        "qid": item.qid,
        "revision": item.revision_url,
        "labels": [v for k, v in item.labels if k in ("de", "en")],
        "aliases": [v for k, v in item.aliases if k in ("de", "en")],
        "description": [
            v["value"]
            for k, v in item.data["descriptions"].items()
            if k in ("de", "en")
        ],
        "claims": {
            p: [c.qid or c.value for c in item.best(p)]
            for p in ("P31", "P17", "P159", "P749", "P127", "P1448", "P856", "P576")
            if item.best(p)
        },
    }


def discover(row: Row, client: WikidataClient) -> dict[str, Any]:
    hits: dict[str, list[str]] = {}
    for term in terms(row):
        for lang in ("de", "en"):
            for qid in search(client, term, lang):
                hits.setdefault(qid, []).append(f"{lang}/{term}")
    items = client.fetch_items(hits)
    return {
        "id": row["id"],
        "name": row["name"],
        "searches": terms(row),
        "candidates": [
            describe(item) | {"via": hits[qid]} for qid, item in items.items()
        ],
    }


def summary(rows: list[Row]) -> dict[str, Any]:
    population = Counter(map(stratum, rows))
    sample = pilot(rows)
    stats = {}
    estimate = 0.0
    for group, size in QUOTAS.items():
        counts = Counter(r["match_status"] for r in sample if stratum(r) == group)
        if counts["unchecked"] or counts.total() != size:
            raise ValueError(f"Incomplete pilot for {group}")
        stats[group] = dict(population=population[group], sample=size, **counts)
        estimate += population[group] * counts["matched"] / size
    return {
        "strata": stats,
        "population": len(rows),
        "sample": len(sample),
        "matched": sum(r["match_status"] == "matched" for r in sample),
        "estimated_matches": round(estimate),
        "weighted_percent": round(100 * estimate / len(rows), 1),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--summary", action="store_true", help="Summarise the reviewed pilot offline"
    )
    args = parser.parse_args()
    with REGISTER.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    if args.summary:
        print(json.dumps(summary(rows), indent=2))
        return
    with Cache() as cache, Client(timeout=60) as http:
        client = WikidataClient(cache, http)
        for row in pilot(rows):
            print(json.dumps(discover(row, client), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
