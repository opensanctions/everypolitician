"""Find the territories, bodies and positions in cadre that extracted tenures belong to."""

import argparse
import csv
import logging
from collections import Counter
from pathlib import Path

from pepkit import Cache
from pepkit.cadre.client import connect
from pepkit.llm import Inference

from jobs.wikipedia_extract.bodies import (
    Known,
    Merged,
    collect,
    match,
    matching,
    merge,
    merging,
)
from jobs.wikipedia_extract.catalogue import assign, typing
from jobs.wikipedia_extract.country import load
from jobs.wikipedia_extract.extract import DEFAULT_MODEL, JOINED, Held, read_tenures
from jobs.wikipedia_extract.offices import (
    Placed,
    Positions,
    place,
    scopes,
    sorting,
    subjects,
    titles,
)
from jobs.wikipedia_extract.places import Places, placement

log = logging.getLogger("jobs.wikipedia_extract.place")

BODIES = [
    "institution",
    "type",
    "territory",
    "territory_id",
    "status",
    "body_id",
    "body_label",
    "tenures",
    "names",
    "reason",
    "note",
]
OFFICES = [
    "office",
    "territory",
    "institution",
    "type",
    "type_confidence",
    "status",
    "position_id",
    "position_label",
    "tenures",
    "titles",
    "confidence",
    "reason",
    "note",
]
PLACED = [
    "key",
    "title",
    "office",
    "territory_id",
    "body_status",
    "body_id",
    "institution",
    "position_status",
    "position_id",
    "position_type",
    "constituency",
    "start",
    "end",
    "status",
    "acting",
    "quote",
    "url",
]


def write_bodies(path: Path, merged: list[Merged]) -> None:
    """Report the institutions, the most used ones first."""

    def size(m: Merged) -> int:
        return sum(mention.types.total() for mention in m.mentions)

    with path.open("w", encoding="utf-8", newline="") as fh:
        out = csv.DictWriter(fh, BODIES)
        out.writeheader()
        for m in sorted(merged, key=lambda m: (-size(m), m.institution.name)):
            out.writerow(
                {
                    "institution": m.institution.name,
                    "type": m.institution.type,
                    "territory": m.territory.label if m.territory else None,
                    "territory_id": m.territory.id if m.territory else None,
                    "status": m.status,
                    "body_id": m.match.id if m.match else None,
                    "body_label": m.match.label if m.match else None,
                    "tenures": size(m),
                    "names": " | ".join(mention.name for mention in m.mentions),
                    "reason": m.institution.reason,
                    "note": m.note,
                }
            )


def write_offices(path: Path, placed: list[Placed]) -> None:
    """Report the offices, the most used ones first."""
    with path.open("w", encoding="utf-8", newline="") as fh:
        out = csv.DictWriter(fh, OFFICES)
        out.writeheader()
        for p in placed:
            out.writerow(
                {
                    "office": p.office.name,
                    "territory": p.territory.label if p.territory else None,
                    "institution": p.titles[0].within,
                    "type": p.type_code,
                    "type_confidence": p.type_confidence,
                    "status": p.status,
                    "position_id": p.match.id if p.match else None,
                    "position_label": p.match.label if p.match else None,
                    "tenures": p.size,
                    "titles": " | ".join(t.title for t in p.titles),
                    "confidence": p.office.confidence,
                    "reason": p.office.reason,
                    "note": p.note,
                }
            )


def write_placed(path: Path, placed: list[Placed]) -> None:
    """Report every tenure with where it goes, which is what an upload needs."""
    rows: list[tuple[Held, Placed]] = [
        (held, p) for p in placed for title in p.titles for held in title.tenures
    ]
    rows.sort(
        key=lambda row: (row[0].key, row[0].tenure.start or "", row[1].office.name)
    )
    with path.open("w", encoding="utf-8", newline="") as fh:
        out = csv.DictWriter(fh, PLACED)
        out.writeheader()
        for held, p in rows:
            body = p.body
            # A new position is only given a type that is beyond doubt.
            sure = p.type_code if p.type_confidence == "high" else None
            out.writerow(
                {
                    "key": held.key,
                    "title": held.tenure.title,
                    "office": p.office.name,
                    "territory_id": p.territory.id if p.territory else None,
                    "body_status": body.status if body else None,
                    "body_id": body.match.id if body and body.match else None,
                    "institution": body.institution.name if body else None,
                    "position_status": p.status,
                    "position_id": p.match.id if p.match else None,
                    "position_type": p.match.position_type_code if p.match else sure,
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
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    country = load(args.country)
    held = read_tenures(args.input / "tenures.csv")
    with Cache() as cache, Inference(cache) as llm, connect() as cadre:
        places = Places(cadre, country.code)
        places.settle(llm, placement(args.model), held)
        mentions = collect(held, places)
        task = merging(args.model, cadre.all_body_types())
        merged = merge(llm, task, country, mentions, places.everywhere)
        match(llm, matching(args.model), Known(cadre), merged)
        write_bodies(args.input / "bodies.csv", merged)

        types = {t.code: t for t in cadre.all_position_types()}
        typed = typing(args.model, types.values())
        found = titles(held, places, merged)
        kinds = assign(llm, typed, subjects(found), types)
        for title in found:
            title.typed = kinds.get(title.key)
        positions = Positions(cadre)
        groups = scopes(found)
        positions.load(p for group in groups for p in positions.candidates(group))
        positions.hints = assign(llm, typed, positions.subjects(groups), types)
        placed = place(llm, sorting(args.model), country, positions, found)
        write_offices(args.input / "offices.csv", placed)
        write_placed(args.input / "placed.csv", placed)
    counts = Counter(f"body: {m.status}" for m in merged)
    for p in placed:
        counts[f"office: {p.status}"] += 1
        counts[f"tenure: {p.status}"] += p.size
    for kind, count in sorted(counts.items()):
        log.info("%5d %s", count, kind)


if __name__ == "__main__":
    main()
