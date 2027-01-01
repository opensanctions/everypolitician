"""Bring possible state bodies, parties and sports bodies from Wikidata into cadre, untyped."""

import argparse
import csv
import logging
import os
from collections import Counter
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO

from pepkit.cadre.bodies import action, described, refresh_body, write_bodies
from pepkit.cadre.facts import ORIGIN
from pepkit.cadre.publish import body_facts
from pepkit.cadre.records import by_qid
from pepkit.cadre.report import csv_stream
from pepkit.cadre.session import Session, session
from pepkit.cadre.territories import areas_for, countries, country_root
from pepkit.llm import Inference
from pepkit.resolve import BodyMention, Resolver, Source
from pepkit.wikidata import QLEVER, Item, SparqlClient, label
from pepkit.wikidata.orgs import subclasses

from jobs.wd_bodies.country import Country
from jobs.wd_bodies.discover import (
    BUSINESS,
    LEADERS,
    MUNICIPAL,
    PARTY,
    SOE,
    SPORTS,
    discover,
    reviewed_classes,
)

log = logging.getLogger("jobs.wd_bodies")

DEFAULT_MODEL = "anthropic:claude-sonnet-5-6"
COLUMNS = [
    "country",
    "qid",
    "label",
    "territory",
    "found_by",
    "leaders",
    "decision",
    "cadre_id",
    "confidence",
    "likely",
    "reason",
]
SOURCE = Source(
    "wikidata",
    ORIGIN,
    """
The source is Wikidata. Each mention is an item of its own, with its names in several
languages. Never put two mentions in one group. A company and its holding, its brand or its
subsidiary are different bodies, as are a ministry and an agency under it.
""",
    descriptive=True,
)


def select(
    api: Session, country: Country, candidates: Mapping[str, set[str]]
) -> tuple[list[dict[str, Any]], dict[str, tuple[Item, str]]]:
    """Check the candidates of a country: a row for each, and those to take with their place."""
    items = api.wd.fetch_items(sorted(candidates))
    owners = country.owners(api.wd, items.values())
    rows: list[dict[str, Any]] = []
    chosen: dict[str, tuple[Item, str]] = {}
    for qid in sorted(candidates, key=lambda q: int(q[1:])):
        row: dict[str, Any] = {
            "qid": qid,
            "found_by": " ".join(sorted(candidates[qid])),
        }
        rows.append(row)
        item = items.get(qid)
        if item is None:
            row |= {"decision": "skip", "reason": "missing on Wikidata"}
            continue
        area, reason = country.place(item, candidates[qid], owners)
        row["label"] = label(item)
        row["leaders"] = sum(len(item.best(p)) for p in LEADERS)
        if item.qid in chosen:
            area, reason = None, f"merged into {item.qid}"
        elif area and not row["label"]:
            area, reason = None, "no name"
        row["reason"] = reason
        if area is None:
            row["decision"] = "skip"
            continue
        row["qid"] = item.qid
        row["territory"] = country.areas[area].label
        chosen[item.qid] = item, area
    return rows, chosen


def run(
    api: Session,
    resolver: Resolver,
    code: str,
    country: Country,
    candidates: Mapping[str, set[str]],
    known: Mapping[str, int],
    write: bool,
    out: TextIO,
    *,
    refresh: bool = False,
) -> Counter[str]:
    """Bring in what cadre lacks of a country's candidates, reporting a row for each."""
    rows, chosen = select(api, country, candidates)
    held = {
        q: {known[k] for k in (q, item.requested) if k in known}
        for q, (item, _) in chosen.items()
    }
    mentions = {}
    for qid, (item, area) in chosen.items():
        if not held[qid]:
            name = label(item)
            mentions[qid] = BodyMention(
                name,
                territory=country.areas[area],
                id=qid,
                **described(body_facts(item, ORIGIN), name),
            )
    plan = resolver.resolve(mentions.values(), home=country.areas[country.root])
    if write:
        write_bodies(
            api.client, api.author, plan, {q: i for q, (i, _) in chosen.items()}
        )
    report = csv.DictWriter(out, COLUMNS)
    report.writeheader()
    counts: Counter[str] = Counter()
    for row in rows:
        qid = row["qid"]
        if row.get("decision") == "skip":
            pass
        elif len(held[qid]) > 1:
            row |= {"decision": "skip", "reason": "redirect would merge bodies"}
        elif held[qid]:
            (row["cadre_id"],) = held[qid]
            row["decision"] = "update" if refresh else "known"
            if refresh and write:
                refresh_body(api.client, api.author, chosen[qid][0])
        else:
            decision = plan.of(mentions[qid])
            row |= {
                "decision": action(decision),
                "cadre_id": decision.thing.id if decision.thing else None,
                "confidence": decision.confidence,
                "likely": " | ".join(f"{t.id}: {t.label}" for t in decision.likely),
                "reason": "; ".join(
                    filter(None, [row["reason"], decision.reason, *decision.notes])
                ),
            }
        counts[row["decision"].partition(":")[0]] += 1
        report.writerow({"country": code, **row})
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("countries", nargs="*", type=str.lower, metavar="country")
    parser.add_argument("--all", action="store_true", help="Every country in cadre")
    parser.add_argument("--write", action="store_true", help="Write to cadre")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Refetch Wikidata and refresh bodies cadre already holds",
    )
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--output", type=Path, help="Directory for a CSV per country")
    args = parser.parse_args()
    if bool(args.countries) == args.all:
        parser.error("Name countries or use --all")
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required to inspect cadre")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    today = datetime.now(UTC).date()
    with session(args.refresh) as api, Inference(api.service.cache) as llm:
        codes = countries(api.territories)
        if unknown := set(args.countries) - set(codes):
            parser.error(f"Not a country in cadre: {', '.join(sorted(unknown))}")
        dump = SparqlClient(api.service.cache, api.service.http, QLEVER)
        roots = {SOE, MUNICIPAL, PARTY, SPORTS, BUSINESS}.union(
            *reviewed_classes().values()
        )
        types = subclasses(roots, dump, api.wd.max_age)
        found, failed = discover(api.service, dump, api.wd.max_age)
        known = {q: b.id for q, b in by_qid(api.client.all_bodies()).items()}
        resolver = Resolver(api.client, llm, args.model, SOURCE)
        for code in codes if args.all else dict.fromkeys(args.countries):
            root = country_root(code)
            regions = [
                qid
                for qid, area in areas_for(root, api.territories).items()
                if area.level.value == "regional" or qid == root
            ]
            country = Country.from_territories(
                root, api.territories, types, today, api.wd.fetch_items(regions)
            )
            candidates: dict[str, set[str]] = {}
            for key in country.country_qids:
                for qid, reasons in found.get(key, {}).items():
                    candidates.setdefault(qid, set()).update(reasons)
            path = args.output / f"{code}.csv" if args.output else None
            with csv_stream(path) as stream:
                counts = run(
                    api,
                    resolver,
                    code,
                    country,
                    candidates,
                    known,
                    args.write,
                    stream,
                    refresh=args.refresh,
                )
            log.info("%s: %s", code, dict(counts))
    if failed:
        raise SystemExit(f"Incomplete, these searches failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
