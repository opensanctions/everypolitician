"""Import the leadership of state-owned enterprises, parties and sports bodies cadre has."""

import argparse
import logging
import os
from collections.abc import Callable, Iterable
from pathlib import Path

import cadet
from cadet import Territory
from pepkit.cadre.publish import Publisher
from pepkit.cadre.report import Report, csv_report, publish_bodies
from pepkit.cadre.session import Session, session
from pepkit.cadre.territories import areas_for, countries, country_root
from pepkit.llm import Inference
from pepkit.wikidata import QLEVER, SparqlClient
from pepkit.wikidata.orgs import subclasses
from pepkit.wikidata.positions import vocabulary
from pepkit.wikidata.tenures import Body

log = logging.getLogger("jobs.wd_leaders")

DEFAULT_MODEL = "anthropic:claude-sonnet-5-6"
STATE_OWNED = {"Q270791", "Q1780371"}  # state-owned enterprise, municipal enterprise
# The source that the positions of each body type carry in cadre. They are older than
# this job: under another name, what is imported already would be imported twice.
SOURCES = {"soe": "wd_soe", "party": "wd_party", "sports": "wd_sports"}


def publisher(kind: str, areas: dict[str, Territory]) -> Publisher:
    """Set up the import for bodies of one type. It never changes the bodies themselves."""
    roles = vocabulary(kind)
    return Publisher(
        SOURCES[kind],
        kind,
        f"wikidata-{kind}-seat",
        areas,
        alignments=roles.alignments,
        unless=roles.unless,
        folds=roles.folds,
        brings_bodies=False,
    )


def select(
    api: Session,
    report: Report,
    held: Iterable[cadet.Body],
    areas: dict[str, Territory],
    only: set[str],
) -> dict[str, dict[str, Body]]:
    """Return the confirmed bodies of a country with their roles, by type and QID."""
    places = {area.id: qid for qid, area in areas.items()}
    here: dict[str, cadet.Body] = {}
    for body in held:
        if body.territory_id not in places or body.status.value != "active":
            continue
        for record in body.records:
            if record.namespace == "wikidata" and (not only or record.key in only):
                here[record.key] = body
    if missing := only - here.keys():
        raise ValueError(f"Not a confirmed body of {report.code}: {sorted(missing)}")
    items = api.wd.fetch_items(sorted(here))
    found: dict[str, dict[str, Body]] = {kind: {} for kind in SOURCES}
    for qid, body in here.items():
        item = items.get(qid)
        if item is None:
            report.row("review", qid, "missing on Wikidata", name=body.label)
            continue
        kind = body.body_type_code
        assert kind is not None
        roles = vocabulary(kind).roles
        found[kind][item.qid] = Body(item, places[body.territory_id], roles)
    return found


def review_dates(classes: dict[str, set[str]]) -> Callable[[Body], None]:
    """Report terms that ended before Wikidata says the state owned the enterprise."""

    def review(body: Body) -> None:
        markers = [
            c
            for p in ("P31", "P1454")
            for c in body.item.claims(p)
            if c.rank != "deprecated" and c.qid and c.qid in classes
        ]
        first = min((min(c.dates("P580"), default="") for c in markers), default="")
        for office in body.offices.values():
            for term in office.terms:
                end = max(term.claim.dates("P582"), default="")
                if first and end and end[: len(first)] < first[: len(end)]:
                    body.issue(term.key, "term predates documented state ownership")

    return review


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("countries", nargs="*", type=str.lower, metavar="country")
    parser.add_argument("--all", action="store_true", help="Every country in cadre")
    parser.add_argument("--type", action="append", choices=SOURCES, dest="types")
    parser.add_argument("--body", action="append", metavar="QID", default=[])
    parser.add_argument("--write", action="store_true", help="Publish to cadre")
    parser.add_argument("--refresh", action="store_true", help="Refetch Wikidata")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--output", type=Path, help="Directory for a CSV per country")
    args = parser.parse_args()
    if bool(args.countries) == args.all:
        parser.error("Name countries or use --all")
    if args.body and len(args.countries) != 1:
        parser.error("--body requires one country")
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required to inspect cadre")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    with session(args.refresh) as api, Inference(api.service.cache) as llm:
        codes = countries(api.territories)
        if unknown := set(args.countries) - set(codes):
            parser.error(f"Not a country in cadre: {', '.join(sorted(unknown))}")
        kinds = args.types or list(SOURCES)
        held = list(api.client.all_bodies(body_type=kinds))
        dump = SparqlClient(api.service.cache, api.service.http, QLEVER)
        review = review_dates(subclasses(STATE_OWNED, dump, api.wd.max_age))
        log.info("%d confirmed bodies", len(held))
        for i, code in enumerate(codes if args.all else dict.fromkeys(args.countries)):
            areas = areas_for(country_root(code), api.territories)
            with csv_report(args.output, code, i) as report:
                found = select(api, report, held, areas, set(args.body))
                for kind, bodies in found.items():
                    if not bodies:
                        continue
                    publish_bodies(
                        api.client,
                        api.wd,
                        api.service,
                        publisher(kind, areas),
                        bodies,
                        report,
                        api.author,
                        args.write,
                        review if kind == "soe" else None,
                        require_holder=True,
                        llm=llm,
                        model=args.model,
                    )
