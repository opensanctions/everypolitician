"""Discover political party leadership in EU countries."""

from datetime import UTC, date, datetime

from cadet import Territory
from pepkit.leadership import Body, Role, Roles, label
from pepkit.wikidata import Item

from jobs.wikidata import EU27
from jobs.wikidata.publish import Publisher
from jobs.wikidata.report import Report
from jobs.wikidata.runner import Session, run, select
from jobs.wikidata.territories import areas_for, country_qids, country_root

LEADER = Role("leader", "Party Leader", "party.head")
DEPUTY = Role("deputy-leader", "Deputy Party Leader", "party.deputy")
# P488 can describe the leader or a separate presiding chair. Likewise a
# secretary-general can be the party leader. Neither proves seniority alone.
CHAIR = Role("chair", "Chair", None)
SECRETARY = Role("secretary-general", "Secretary-General", None)
VICE_CHAIR = Role("deputy-chair", "Deputy Chair", None)
TREASURER = Role("treasurer", "Treasurer", "party.senior_official")
BOARD = Role("board-member", "Board Member", "party.board_member")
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
    job = Publisher("wd_party", "party", "wikidata-party-seat", areas)
    places = " ".join("wd:" + q for q in sorted(country_qids(root, areas)))
    rows = api.service.select(
        f"""SELECT DISTINCT ?item ?class WHERE {{
        VALUES ?country {{ {places} }}
        ?item wdt:P17 ?country ; wdt:P31 ?class .
        ?class wdt:P279* wd:Q7278 .
    }}""",
        api.wd.max_age,
    )
    parties = {r["item"].qid for r in rows}
    classes = {r["class"].qid for r in rows}
    keys = select(parties, selected)
    items = api.wd.fetch_items(keys)
    today = datetime.now(UTC).date()
    bodies = {}
    for q in keys:
        item = items.get(q)
        if not item:
            report.row("review", q, "missing party")
            continue
        area, reason = jurisdiction(item, root, areas, classes, parties, today)
        if area:
            bodies[item.qid] = Body(item, area, ROLES)
        else:
            report.row("review", q, reason, item.revision_url, name=label(item))
    return job, bodies


if __name__ == "__main__":
    run(__doc__, EU27, discover, "--eu27")
