"""Find the organisations of the BMF register in cadre, and add those it lacks."""

import argparse
import csv
import logging
from collections import Counter
from pathlib import Path

from cadet import CadreClient, NotFound, Territory
from pepkit import Cache
from pepkit.cadre.client import connect
from pepkit.llm import Inference
from pepkit.resolve import BodyMention, Plan, Resolver, Source

from jobs.de_soe.reconcile import REGISTER, Row, pilot

log = logging.getLogger("jobs.de_soe.upload")

DEFAULT_MODEL = "anthropic:claude-sonnet-5-6"
SOURCE = Source(
    namespace="bmf-beteiligungen",
    origin="de_soe",
    guidance="""
The source is a register of the German Federal Ministry of Finance: companies in which the
federal government holds a stake, directly or through other companies, and federal bodies.
It includes minority stakes, foreign subsidiaries and former holdings. Every entry is a
body. A legal form such as GmbH, AG or Ltd. is part of the name: leaving it out is no
difference, but another legal form or another seat mostly means another company. Subsidiaries
of one group have similar names and are different bodies.
""",
)
COLUMNS = [
    "id",
    "name",
    "country",
    "status",
    "body_id",
    "label",
    "type",
    "type_confidence",
    "confidence",
    "likely",
    "reason",
    "note",
]


def mention(row: Row, territory: Territory | None) -> BodyMention:
    details = {
        "Seat": row["city"],
        "Kind of entry": row["category"].replace("_", " "),
        "Group": row["group"],
        "Shareholders": "; ".join(filter(None, row["shareholders"].split("|"))),
    }
    return BodyMention(
        row["name"],
        aliases=[a for a in row["aliases"].split("|") if a],
        territory=territory,
        details=[f"{name}: {value}" for name, value in details.items() if value],
        id=row["id"],
    )


def territories(client: CadreClient, rows: list[Row]) -> dict[str, Territory]:
    found: dict[str, Territory] = {}
    for code in sorted({r["country"] for r in rows if r["country"]}):
        try:
            found[code] = client.get_territory(code.lower())
        except NotFound:
            log.warning("cadre has no territory %s", code)
    return found


def write_report(
    path: Path, rows: list[Row], plan: Plan, found: list[BodyMention]
) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        out = csv.DictWriter(fh, COLUMNS)
        out.writeheader()
        for row, body in zip(rows, found, strict=True):
            d = plan.of(body)
            out.writerow(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "country": row["country"],
                    "status": d.status,
                    "body_id": d.thing.id if d.thing else None,
                    "label": d.thing.label if d.thing else None,
                    "type": d.type_guess or (d.thing.type_code if d.thing else None),
                    "type_confidence": d.type_confidence,
                    "confidence": d.confidence,
                    "likely": " | ".join(f"{t.id}: {t.label}" for t in d.likely),
                    "reason": d.reason,
                    "note": ". ".join(d.notes),
                }
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="Report directory")
    parser.add_argument("--pilot", action="store_true", help="Only the reviewed sample")
    parser.add_argument("--write", action="store_true", help="Write to cadre")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    with REGISTER.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    if args.pilot:
        rows = pilot(rows)
    args.output.mkdir(parents=True, exist_ok=True)
    with Cache() as cache, Inference(cache) as llm, connect() as cadre:
        places = territories(cadre, rows)
        found = [mention(row, places.get(row["country"])) for row in rows]
        plan = Resolver(cadre, llm, args.model, SOURCE).resolve(found)
        if args.write:
            plan.write(cadre)
        write_report(args.output / "bodies.csv", rows, plan, found)
    for status, count in Counter(d.status for d in plan.bodies).most_common():
        log.info("%5d %s", count, status)


if __name__ == "__main__":
    main()
