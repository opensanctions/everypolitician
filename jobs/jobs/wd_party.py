"""Discover political party leadership in EU countries."""

import argparse
import logging
import os
from datetime import UTC, date, datetime
from pathlib import Path

from cadet import Territory
from pepkit.cadre.publish import Publisher
from pepkit.cadre.report import Report, csv_report, publish_bodies
from pepkit.cadre.session import Session, session
from pepkit.cadre.territories import EU27, areas_for, country_qids, country_root
from pepkit.wikidata import Item, label
from pepkit.wikidata.orgs import by_country
from pepkit.wikidata.positions import Role, Roles
from pepkit.wikidata.tenures import Body

ALIGNMENTS = {
    "leader": "party.head",
    "deputy-leader": "party.deputy",
    "treasurer": "party.senior_official",
    "board-member": "party.board_member",
}

LEADER = Role("leader", "Party Leader")
DEPUTY = Role("deputy-leader", "Deputy Party Leader")
# P488 can describe the leader or a separate presiding chair. Likewise a
# secretary-general can be the party leader. Neither proves seniority alone.
CHAIR = Role("chair", "Chair")
SECRETARY = Role("secretary-general", "Secretary-General")
VICE_CHAIR = Role("deputy-chair", "Deputy Chair")
TREASURER = Role("treasurer", "Treasurer")
BOARD = Role("board-member", "Board Member")
ROLES = Roles(
    {"P488": CHAIR, "P3975": SECRETARY, "P3320": BOARD},
    {
        "Q1553195": LEADER,
        "Q5261098": DEPUTY,
        "Q6501749": SECRETARY,
        "Q1127270": VICE_CHAIR,
        "Q388338": TREASURER,
        "Q2824523": BOARD,
    },
    {
        CHAIR: {"Q1553195": LEADER, "Q5261098": DEPUTY, "Q1127270": VICE_CHAIR},
        SECRETARY: {"Q1553195": LEADER},
        BOARD: {"Q388338": TREASURER, "Q1127270": VICE_CHAIR, "Q5261098": DEPUTY},
    },
    qualifiers=("P108", "P2389", "P102"),
)


def jurisdiction(
    item: Item,
    root: str,
    areas: dict[str, Territory],
    classes: set[str],
    parties: set[str],
    today: date,
) -> tuple[str | None, str]:
    kinds = item.current_qids("P31", today)
    if not kinds & classes or kinds & {"Q303329", "Q40482169"}:
        return None, "no current party type or excluded type"
    if any(
        not c.time or c.time <= today.isoformat()[: len(c.time)]
        for p in ("P576", "P582")
        for c in item.best(p)
    ):
        return None, "dissolved party or uncertain end"
    countries = country_qids(root, areas)
    country = item.current_qids("P17", today)
    if not country or country - countries:
        return None, "missing or conflicting country"
    # P361 can also denote an electoral alliance. A domestic party parent
    # requires positive evidence for the branch's territory.
    parents = item.current_qids("P749", today) | (
        item.current_qids("P361", today) & parties
    )
    local = (
        item.current_qids("P1001", today) | item.current_qids("P131", today)
    ) - countries
    if parents and (len(parents) != 1 or parents - parties or not local):
        return None, "unresolved party branch"
    if local - areas.keys() or len({areas[q].id for q in local}) > 1:
        return None, "unresolved party jurisdiction"
    return min(local, default=root), ""


def discover(
    api: Session,
    report: Report,
    selected: set[str],
) -> tuple[Publisher, dict[str, Body]]:
    root = country_root(report.code)
    areas = areas_for(root, api.territories)
    job = Publisher(
        "wd_party", "party", "wikidata-party-seat", areas, alignments=ALIGNMENTS
    )
    candidates = by_country(
        api.service, country_qids(root, areas), "Q7278", api.wd.max_age
    )
    parties = set(candidates)
    if outside := selected - parties:
        raise ValueError(f"Outside the candidate set: {sorted(outside)}")
    keys = sorted(selected or parties)
    items = api.wd.fetch_items(keys)
    today = datetime.now(UTC).date()
    bodies = {}
    for q in keys:
        item = items.get(q)
        if not item:
            report.row("review", q, "missing party")
            continue
        area, reason = jurisdiction(item, root, areas, candidates[q], parties, today)
        if area:
            bodies[item.qid] = Body(item, area, ROLES)
        else:
            report.row("review", q, reason, item.revision_url, name=label(item))
    return job, bodies


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scopes", nargs="*", type=str.lower)
    parser.add_argument("--eu27", action="store_true", dest="all")
    parser.add_argument("--body", action="append", metavar="QID", default=[])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="Publish to cadre")
    mode.add_argument("--dry-run", action="store_true", help="Preview only (default)")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--output", type=Path, help="Directory for a CSV per scope")
    args = parser.parse_args()
    codes = sorted(EU27)
    if bool(args.scopes) == args.all or set(args.scopes) - set(codes):
        parser.error(f"Choose from {', '.join(codes)} or --eu27")
    if args.body and len(args.scopes) != 1:
        parser.error("--body requires one scope")
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required to inspect cadre")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    with session(args.refresh) as api:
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
                    not args.write,
                    require_holder=True,
                )


if __name__ == "__main__":
    main()
