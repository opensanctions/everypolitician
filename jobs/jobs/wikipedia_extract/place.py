"""Find the bodies and positions that extracted tenures belong to in cadre, or add them."""

import argparse
import csv
import logging
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from pepkit import Cache
from pepkit.cadre.client import connect
from pepkit.llm import Inference
from pepkit.resolve import BodyMention, Decision, OfficeMention, Plan, Resolver, Source

from jobs.wikipedia_extract.country import Country, load
from jobs.wikipedia_extract.extract import (
    DEFAULT_MODEL,
    JOINED,
    Held,
    read_tenures,
    require_complete,
)

log = logging.getLogger("jobs.wikipedia_extract.place")

GUIDANCE = """
The source is Wikipedia articles about the office holders of one country. Institutions are
named in passing, often loosely.
"""
DECISIONS = [
    "name",
    "territory",
    "body",
    "type",
    "type_confidence",
    "status",
    "id",
    "remembered",
    "confidence",
    "tenures",
    "mentions",
    "names",
    "likely",
    "reason",
    "note",
]
PLACED = [
    "key",
    "title",
    "position",
    "position_status",
    "position_id",
    "position_type",
    "body",
    "body_status",
    "body_id",
    "territory_id",
    "constituency",
    "start",
    "end",
    "status",
    "acting",
    "quote",
    "url",
]


def source(country: Country) -> Source:
    guidance = f"{GUIDANCE.strip()}\n\n{country.notes.strip()}"
    return Source("wikipedia-extract", "wikipedia_extract", guidance)


def mention(held: Held) -> OfficeMention:
    """Pass on what an article says about an office. Its places belong to the person."""
    t = held.tenure
    said: dict[str, Any] = {"subject": held.key, "quotes": t.quotes, "url": held.url}
    body = None
    if t.body:
        kind = f"Type, by the article's wording: {t.body.type}"
        body = BodyMention(
            t.body.name, territory=t.body.territory, details=[kind], **said
        )
    return OfficeMention(t.title, body=body, territory=t.territory, **said)


def write_decisions(path: Path, decisions: Iterable[Decision]) -> None:
    """Report what became of each body or position, the most used ones first."""
    with path.open("w", encoding="utf-8", newline="") as fh:
        out = csv.DictWriter(fh, DECISIONS)
        out.writeheader()
        for d in sorted(decisions, key=lambda d: (-d.size, d.text, d.wordings[0].key)):
            scope, thing = d.wordings[0].scope, d.thing
            territory = thing.territory if thing else scope.territory
            out.writerow(
                {
                    "name": d.text,
                    "territory": territory.label if territory else None,
                    "body": scope.body.label if scope.body else scope.within,
                    "type": d.type_guess or (thing.type_code if thing else None),
                    "type_confidence": d.type_confidence,
                    "status": d.status,
                    "id": thing.id if thing else None,
                    "remembered": d.remembered,
                    "confidence": d.confidence,
                    "tenures": d.size,
                    "mentions": " | ".join(w.text for w in d.wordings),
                    "names": " | ".join(f"{n.value} [{n.lang}]" for n in d.names),
                    "likely": " | ".join(f"{t.id}: {t.label}" for t in d.likely),
                    "reason": d.reason,
                    "note": ". ".join(d.notes),
                }
            )


def write_placed(
    path: Path, tenures: list[Held], offices: list[OfficeMention], plan: Plan
) -> None:
    """Report every tenure with where it goes, which is what its upload needs."""
    with path.open("w", encoding="utf-8", newline="") as fh:
        out = csv.DictWriter(fh, PLACED)
        out.writeheader()
        for held, office in zip(tenures, offices, strict=True):
            position = plan.of(office)
            body = plan.of(office.body) if office.body else None
            thing = position.thing
            out.writerow(
                {
                    "key": held.key,
                    "title": held.tenure.title,
                    "position": position.text,
                    "position_status": position.status,
                    "position_id": thing.id if thing else None,
                    "position_type": thing.type_code if thing else None,
                    "body": body.text if body else None,
                    "body_status": body.status if body else None,
                    "body_id": body.thing.id if body and body.thing else None,
                    "territory_id": thing.territory.id if thing else None,
                    "quote": JOINED.join(held.tenure.quotes),
                    "url": held.url,
                    **held.tenure.model_dump(
                        include={"constituency", "start", "end", "status", "acting"}
                    ),
                }
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("country", help="Territory code of a country file")
    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="Directory of an extraction's reports; the new ones go there too",
    )
    parser.add_argument("--write", action="store_true", help="Write to cadre")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    country = load(args.country)
    require_complete(args.input)
    tenures = read_tenures(args.input / "tenures.csv")
    offices = [mention(held) for held in tenures]
    with Cache() as cache, Inference(cache) as llm, connect() as cadre:
        home = cadre.get_territory(country.code)
        plan = Resolver(cadre, llm, args.model, source(country)).resolve(offices, home)
        if args.write:
            plan.write(cadre)
    write_decisions(args.input / "bodies.csv", plan.bodies)
    write_decisions(args.input / "positions.csv", plan.positions)
    write_placed(args.input / "placed.csv", tenures, offices, plan)
    counts = Counter(f"body: {d.status}" for d in plan.bodies)
    for decision in plan.positions:
        counts[f"position: {decision.status}"] += 1
        counts[f"tenure: {decision.status}"] += decision.size
    for kind, count in sorted(counts.items()):
        log.info("%5d %s", count, kind)


if __name__ == "__main__":
    main()
