"""Import international organisations and their leadership by scope (eu, un, zz)."""

import argparse
import csv
import logging
import os
from pathlib import Path

from pepkit.cadre.publish import Publisher
from pepkit.cadre.report import Report, csv_report, publish_bodies
from pepkit.cadre.session import Session, session
from pepkit.llm import Inference
from pepkit.refdata import refdata_path
from pepkit.wikidata.positions import vocabulary
from pepkit.wikidata.tenures import Body

DEFAULT_MODEL = "anthropic:claude-sonnet-5-6"


def discover(
    api: Session,
    report: Report,
    selected: set[str],
) -> tuple[Publisher, dict[str, Body]]:
    with refdata_path("intl_orgs.csv").open(encoding="utf-8") as f:
        registry = {r["qid"]: r for r in csv.DictReader(f)}
    io = vocabulary("io")
    code = report.code
    job = Publisher(
        "wd_io",
        "io",
        "wikidata-io-seat",
        {code: api.client.get_territory(code)},
        "rigour",
        io.alignments,
    )
    scoped = {q for q, org in io.bodies.items() if org.scope == code}
    if outside := selected - scoped:
        raise ValueError(f"Outside the candidate set: {sorted(outside)}")
    keys = sorted(selected or scoped)
    items = api.wd.fetch_items(keys)
    bodies = {}
    for q in keys:
        if registry[q]["scope"] != code:
            raise ValueError("Registry scope mismatch for " + q)
        item = items.get(q)
        if not item or item.qid != q:
            report.row("review", q, "missing or redirected registry entry")
            continue
        bodies[q] = Body(item, code, io.bodies[q].roles)
    return job, bodies


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scopes", nargs="*", type=str.lower)
    parser.add_argument("--all", action="store_true", dest="all")
    parser.add_argument("--body", action="append", metavar="QID", default=[])
    parser.add_argument("--write", action="store_true", help="Publish to cadre")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--output", type=Path, help="Directory for a CSV per scope")
    args = parser.parse_args()
    codes = sorted({o.scope for o in vocabulary("io").bodies.values()})
    if bool(args.scopes) == args.all or set(args.scopes) - set(codes):
        parser.error(f"Choose from {', '.join(codes)} or --all")
    if args.body and len(args.scopes) != 1:
        parser.error("--body requires one scope")
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required to inspect cadre")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    with session(args.refresh) as api, Inference(api.service.cache) as llm:
        for i, code in enumerate(codes if args.all else dict.fromkeys(args.scopes)):
            with csv_report(args.output, code, i) as report:
                job, bodies = discover(api, report, set(args.body))
                publish_bodies(
                    api.client,
                    api.wd,
                    api.service,
                    job,
                    bodies,
                    report,
                    api.author,
                    args.write,
                    require_holder=True,
                    llm=llm,
                    model=args.model,
                )
