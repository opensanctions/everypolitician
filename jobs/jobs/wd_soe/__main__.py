"""Research and import Wikidata SOEs for one or more EU member states."""

import argparse
import logging
import os
from datetime import UTC, datetime
from pathlib import Path

from cadet import CadreClient
from httpx2 import HTTPError
from pepkit.cache import RateLimited
from pepkit.cadre.publish import Publisher
from pepkit.cadre.report import Report, csv_report, publish_bodies
from pepkit.cadre.session import session
from pepkit.cadre.territories import EU27, country_root
from pepkit.llm import Inference
from pepkit.wikidata import QLEVER, SparqlClient, WikidataClient, label
from pepkit.wikidata.positions import vocabulary
from pepkit.wikidata.tenures import Body

from jobs.wd_soe.discover import (
    MUNICIPAL,
    SOE,
    Country,
    classes,
    ownership,
    typed,
)

log = logging.getLogger("jobs.wd_soe")

DEFAULT_MODEL = "anthropic:claude-sonnet-5-6"


def review_dates(country: Country, body: Body) -> None:
    markers = [
        c
        for p in ("P31", "P1454")
        for c in body.item.claims(p)
        if c.rank != "deprecated"
        and c.qid
        and country.types.get(c.qid, set()) & {SOE, MUNICIPAL}
    ]
    first = min((min(c.dates("P580"), default="") for c in markers), default="")
    for office in body.offices.values():
        for term in office.terms:
            end = max(term.claim.dates("P582"), default="")
            if first and end and end[: len(first)] < first[: len(end)]:
                body.issue(term.key, "term predates documented state ownership")


def run(
    client: CadreClient,
    wd: WikidataClient,
    service: SparqlClient,
    dump: SparqlClient,
    country: Country,
    candidates: set[str],
    report: Report,
    author: int,
    write: bool,
    *,
    ownership_only: bool = False,
    focused: bool = False,
    llm: Inference,
    model: str,
) -> None:
    try:
        paths: dict[str, set[str]] = {}
        for root in [] if focused else sorted(country.country_qids):
            try:
                found = ownership(dump, root, set(country.areas), wd.max_age)
            except RateLimited:
                # Reserve the live query budget for appointment discovery during
                # imports. A separate report run can use it for ownership too.
                if not ownership_only:
                    raise
                log.info("%s: requesting ownership from live Wikidata", report.code)
                found = ownership(service, root, set(country.areas), wd.max_age)
            for q, chains in found.items():
                paths.setdefault(q, set()).update(chains)
    except (RuntimeError, TypeError, ValueError, HTTPError, KeyError) as exc:
        # Only the review queue depends on QLever. Leave an explicit gap.
        log.error("%s: incomplete ownership discovery: %s", report.code, exc)
        report.row("incomplete", country.root, "ownership discovery failed", str(exc))
    for q in sorted(paths.keys() - candidates):
        report.row("review", q, "ownership only", " | ".join(sorted(paths[q])))
    if ownership_only:
        log.info("%s: %s", report.code, dict(report.counts))
        return
    items = wd.fetch_items(sorted(candidates))
    for q in sorted(candidates - items.keys()):
        report.row("review", q, "missing enterprise")
    owners = country.owners(wd, items.values())
    bodies: dict[str, Body] = {}
    for item in items.values():
        area, issue = country.jurisdiction(item, owners)
        if not area:
            report.row("review", item.qid, issue, item.revision_url, name=label(item))
        elif item.qid not in bodies or item.requested != item.qid:
            bodies[item.qid] = Body(item, area, vocabulary("soe").roles)
            if issue:
                report.row(
                    "jurisdiction",
                    item.qid,
                    issue,
                    item.revision_url,
                    name=label(item),
                    area=area,
                )
    log.info(
        "%s: %d candidates, %d qualifying bodies, %d ownership paths",
        report.code,
        len(candidates),
        len(bodies),
        len(paths),
    )
    job = Publisher(
        "wd_soe",
        "soe",
        "wikidata-soe-seat",
        country.areas,
        alignments=vocabulary("soe").alignments,
    )
    publish_bodies(
        client,
        wd,
        service,
        job,
        bodies,
        report,
        author,
        write,
        lambda body: review_dates(country, body),
        llm=llm,
        model=model,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("countries", nargs="*", type=str.lower)
    parser.add_argument("--eu27", action="store_true")
    parser.add_argument(
        "--body",
        action="append",
        metavar="QID",
        help="Limit a single country to selected enterprises and skip the ownership queue",
    )
    parser.add_argument("--write", action="store_true", help="Publish to cadre")
    parser.add_argument(
        "--ownership-report",
        action="store_true",
        help="Only generate the ownership review queue, without publishing to cadre",
    )
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--output", type=Path, help="Directory for a CSV per country")
    args = parser.parse_args()
    if bool(args.countries) == args.eu27 or set(args.countries) - set(EU27):
        parser.error("Provide EU member country codes or --eu27")
    if args.body and (args.ownership_report or len(args.countries) != 1):
        parser.error(
            "--body requires one country and cannot be used with --ownership-report"
        )
    if args.write and args.ownership_report:
        parser.error("--ownership-report never writes to cadre")
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required to inspect cadre")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    codes = EU27 if args.eu27 else list(dict.fromkeys(args.countries))
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    today = datetime.now(UTC).date()
    with session(args.refresh) as api, Inference(api.service.cache) as llm:
        client, wd, service = api.client, api.wd, api.service
        dump = SparqlClient(service.cache, service.http, QLEVER)
        territories = api.territories
        types = {} if args.ownership_report else classes(service, wd.max_age)
        candidates = typed(service, wd.max_age)
        incomplete = []
        for i, code in enumerate(codes):
            qid = country_root(code)
            country = Country.from_territories(qid, territories, types, today)
            enterprises = {
                q for key in country.country_qids for q in candidates.get(key, set())
            }
            if args.body:
                if outside := set(args.body) - enterprises:
                    raise ValueError(f"Outside the candidate set: {sorted(outside)}")
                enterprises = set(args.body)
            with csv_report(args.output, code, i, "enterprise") as report:
                run(
                    client,
                    wd,
                    service,
                    dump,
                    country,
                    enterprises,
                    report,
                    api.author,
                    args.write,
                    ownership_only=args.ownership_report,
                    focused=bool(args.body),
                    llm=llm,
                    model=args.model,
                )
                if report.counts["incomplete"]:
                    incomplete.append(code)
        if incomplete:
            raise SystemExit("Incomplete ownership reports: " + ", ".join(incomplete))


if __name__ == "__main__":
    main()
