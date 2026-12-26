"""Inspect Wikidata jurisdictions and optionally publish current units to cadre-test."""

import argparse
import csv
import logging
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO

from httpx2 import Client
from pepkit import Cache
from pepkit.cadre.client import connect
from pepkit.cadre.territories import EU27
from pepkit.wikidata import SparqlClient, WikidataClient

from jobs.wd_territories import lau
from jobs.wd_territories.inventory import Unit, discover, outside_inventory, resolve
from jobs.wd_territories.publish import TEST_URL, publish, verify, writable
from jobs.wd_territories.spec import COUNTRIES, Spec, load

log = logging.getLogger(__name__)


def report(
    spec: Spec, rows: list[Unit], output: TextIO, *, header: bool = True
) -> None:
    writer = csv.writer(output)
    if header:
        writer.writerow(
            [
                "country",
                "kind",
                "level",
                "qid",
                "label",
                "parent",
                "alternatives",
                "population",
                "observed",
                "status",
                "ended",
                "issue",
                "evidence",
                "cadre_id",
                "cadre_parent_id",
                "refine",
                "cadre_population",
                "population_review",
            ]
        )
    for row in rows:
        kind = spec.kinds.get(row.kind)
        old = row.existing
        review = []
        if row.population is not None:
            if not row.observed:
                review.append("undated")
            if old and old.population is not None and old.population != row.population:
                if (old.population >= 50000) != (row.population >= 50000):
                    review.append("threshold change")
                else:
                    review.append("different")
        writer.writerow(
            [
                spec.country,
                row.kind,
                kind.level if kind else "",
                row.qid,
                row.label,
                row.parent,
                " ".join(sorted(row.alternatives)),
                row.population,
                row.observed,
                row.status,
                row.ended,
                row.issue,
                row.evidence,
                old.id if old else None,
                old.parent_id if old else None,
                "refine" if row.refine else "",
                old.population if old else None,
                ", ".join(review),
            ]
        )
    if roster := spec.membership:
        found = {
            code
            for u in rows
            if u.kind in roster.kinds and u.status == "active"
            for code in u.codes.get(roster.identifier, set())
        }
        missing = roster.read().keys() - found
        if missing:
            print(
                f"{roster.file} unmatched codes: {', '.join(sorted(missing))}",
                file=sys.stderr,
            )
    print(
        "country kind candidates current excluded former unresolved unknown_pop >=50000",
        file=sys.stderr,
    )
    for name in sorted(set(spec.kinds) | {u.kind for u in rows}):
        group = [u for u in rows if u.kind == name]
        current = [u for u in group if not u.issue]
        excluded = sum(u.issue.startswith("excluded:") for u in group)
        former = sum(u.issue in ("dissolved", "former", "historical") for u in group)
        print(
            spec.country,
            name,
            len(group),
            len(current),
            excluded,
            former,
            len(group) - len(current) - excluded - former,
            sum(u.population is None for u in current),
            sum(u.population is not None and u.population >= 50000 for u in current),
            file=sys.stderr,
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m jobs.wd_territories", description=__doc__
    )
    available = sorted(p.stem for p in COUNTRIES.glob("*.yml"))
    parser.add_argument(
        "countries", nargs="*", help=f"Configured countries: {', '.join(available)}"
    )
    parser.add_argument(
        "--eu27", action="store_true", help="Require specifications for every EU member"
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Bypass cached Wikidata items and SPARQL results",
    )
    parser.add_argument("--write", action="store_true", help="Publish to cadre-test")
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Skip existing territories except to fill missing population",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=6,
        help="Concurrent writes within one kind (default 6)",
    )
    parser.add_argument(
        "--rate",
        type=float,
        default=9,
        help="Maximum cadre requests per second across workers (default 9)",
    )
    parser.add_argument("--output", type=Path, help="Directory for one CSV per country")
    parser.add_argument(
        "--lau", type=Path, help="Compare against a directory of Eurostat country CSVs"
    )
    args = parser.parse_args()
    if bool(args.countries) == args.eu27:
        parser.error("Provide country codes or --eu27")
    if args.resume and not args.write:
        parser.error("--resume requires --write")
    if args.lau and not args.output:
        parser.error("--lau requires --output for the comparison reports")
    if args.lau and args.lau.resolve() == args.output.resolve():
        parser.error("Choose different directories for --lau and --output")
    if not 1 <= args.workers <= 50 or not 0 < args.rate <= 100:
        parser.error(
            "Use 1–50 workers and a positive rate of at most 100 requests per second"
        )
    if args.write and not writable(os.environ.get("CADRE_API_URL", "")):
        parser.error(f"--write requires CADRE_API_URL={TEST_URL} or a local http URL")
    codes = (
        EU27
        if args.eu27
        else list(dict.fromkeys(code.lower() for code in args.countries))
    )
    missing = [code for code in codes if code not in available]
    if missing:
        parser.error(
            f"No specification for {', '.join(missing)}. Configured: {', '.join(available)}"
        )
    try:
        specs = [load(code) for code in codes]
        rosters = {s.country: lau.read(s, args.lau) for s in specs} if args.lau else {}
    except (ValueError, FileNotFoundError) as exc:
        parser.error(str(exc))
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required to inspect existing territories")
    today = datetime.now(UTC).date()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    with (
        Cache() as cache,
        connect(cache=cache, interval=1 / args.rate, timeout=60) as client,
        Client(timeout=75) as http,
    ):
        known = list(client.all_territories())
        wd = WikidataClient(cache, http, refresh=args.refresh)
        service = SparqlClient(cache, http)
        for i, spec in enumerate(specs):
            log.info("Inspecting %s", spec.country)
            graph = discover(spec, wd, service, today)
            rows = resolve(spec, graph, known)
            for territory in outside_inventory(spec, rows, known):
                print(
                    f"{spec.country} outside inventory: {territory.id} {territory.label}",
                    file=sys.stderr,
                )
            if args.output:
                args.output.mkdir(parents=True, exist_ok=True)
                with (args.output / f"{spec.country}.csv").open(
                    "w", newline="", encoding="utf-8"
                ) as output:
                    report(spec, rows, output)
                if spec.country in rosters:
                    summary = lau.compare(
                        spec,
                        rows,
                        rosters[spec.country],
                        args.output / f"{spec.country}.lau.csv",
                    )
                    log.info("%s LAU %s", spec.country, dict(summary))
            else:
                report(spec, rows, sys.stdout, header=i == 0)
            if args.write:
                counts = publish(
                    client, cache, spec, rows, workers=args.workers, resume=args.resume
                )
                print(spec.country, dict(counts), file=sys.stderr)
                known = list(client.all_territories())
                checked = verify(spec, rows, known)
                log.info("%s verified %d current territories", spec.country, checked)


if __name__ == "__main__":
    main()
