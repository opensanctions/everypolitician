"""Give the bodies in cadre that came without a type the one that a model is certain of."""

import argparse
import csv
import logging
import os
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import TextIO

import cadet
from cadet import CadreClient
from pepkit.cadre.facts import ORIGIN
from pepkit.cadre.publish import body_facts
from pepkit.cadre.report import csv_stream
from pepkit.cadre.session import Session, session
from pepkit.cadre.territories import areas_for, countries, country_root
from pepkit.llm import Failure, Inference, Pending
from pepkit.refdata import refdata_path
from pepkit.resolve import Aligner, Thing
from pepkit.wikidata import Claim, Item, label

log = logging.getLogger("jobs.body_alignment")

DEFAULT_MODEL = "anthropic:claude-sonnet-5-6"
# The municipal administrations of France and the ayuntamientos of Spain. There are tens
# of thousands, all alike, so they aren't worth a question each.
MUNICIPAL = {"Q86442081", "Q22996476"}
# What tells a state enterprise from a private company or an agency.
EVIDENCE = {
    "P31": "classes",
    "P1454": "legal form",
    "P127": "owned by",
    "P749": "parent organisation",
}
COLUMNS = [
    "id",
    "qid",
    "label",
    "territory",
    "expected",
    "pick",
    "confidence",
    "written",
    "reason",
]


def evidence(
    api: Session, items: Mapping[str, Item], today: date
) -> dict[str, list[str]]:
    """Write what Wikidata says of each body's kind and owners, for a model to read."""
    claims = {
        (qid, prop): [c for c in item.claims(prop) if c.current(today) and c.qid]
        for qid, item in items.items()
        for prop in EVIDENCE
    }
    linked = api.wd.fetch_items(
        sorted({c.qid for found in claims.values() for c in found if c.qid})
    )

    def name(claim: Claim) -> str:
        item = linked.get(claim.qid or "")
        share = next(
            (s.quantity for s in claim.qualifiers("P1107") if s.quantity), None
        )
        text = label(item) if item else claim.qid or ""
        return f"{text} ({share:.0%})" if share is not None else text

    lines: dict[str, list[str]] = {qid: [] for qid in items}
    for (qid, prop), found in claims.items():
        if found:
            lines[qid].append(f"{EVIDENCE[prop]}: {'; '.join(map(name, found))}")
    return lines


def queue(
    api: Session, areas: set[int], limit: int | None, today: date
) -> tuple[list[cadet.Body], dict[int, Item]]:
    """Return the untyped bodies of some territories, and their Wikidata items by id."""
    bodies = [
        b
        for b in api.client.all_bodies(aligned=False)
        if b.territory_id in areas and b.status.value == "active"
    ]
    qids = {b.id: r.key for b in bodies for r in b.records if r.namespace == "wikidata"}
    items = api.wd.fetch_items(sorted(set(qids.values())))
    held = {id: items[qid] for id, qid in qids.items() if qid in items}
    chosen = [
        b
        for b in bodies
        if b.id not in held or not held[b.id].current_qids("P31", today) & MUNICIPAL
    ]
    log.info("%d untyped, %d of them municipal", len(bodies), len(bodies) - len(chosen))
    return chosen[:limit], held


def apply(client: CadreClient, id: int, code: str, note: str) -> str:
    """Store a type on a body that is still without one."""
    if client.get_body(id).body_type_code is not None:
        return "typed meanwhile"
    data = {"body_type_code": code, "audit": {"note": note}}
    client.write("bodies", client.ref("ep", str(id)), data)
    return "yes"


def run_align(
    api: Session,
    aligner: Aligner,
    areas: set[int],
    limit: int | None,
    write: bool,
    out: TextIO,
    today: date,
) -> Counter[str]:
    """Ask for a type for each untyped body, and store the certain ones with `write`."""
    bodies, held = queue(api, areas, limit, today)
    lines = evidence(
        api, {str(b.id): held[b.id] for b in bodies if b.id in held}, today
    )
    task = aligner.task("bodies")
    report = csv.DictWriter(out, COLUMNS)
    report.writeheader()
    counts: Counter[str] = Counter()
    for found in aligner.align("bodies", [b.id for b in bodies], lines):
        id = found.thing.id
        assert id is not None
        row = {
            "id": id,
            "qid": held[id].qid if id in held else "",
            "label": found.thing.label,
            "territory": found.thing.territory.label,
        }
        if isinstance(found.answer, Failure):
            waiting = isinstance(found.answer, Pending)
            row |= {
                "written": "waiting" if waiting else "failed",
                "reason": str(found.answer.error),
            }
        else:
            code, reason = found.certain, found.answer.reason
            written = "no"
            if code:
                note = f"{task.note}: {reason}"
                written = apply(api.client, id, code, note) if write else "dry run"
            row |= {
                "pick": found.answer.code or "",
                "confidence": found.answer.confidence,
                "written": written,
                "reason": reason,
            }
        counts[str(row["written"])] += 1
        report.writerow(row)
        out.flush()
    return counts


def read_gold() -> list[dict[str, str]]:
    with refdata_path("body_gold.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def run_eval(
    api: Session, aligner: Aligner, cases: Iterable[Mapping[str, str]], out: TextIO
) -> Counter[str]:
    """Ask for the types of bodies whose type is known. They needn't be in cadre."""
    gold = {case["qid"]: case for case in cases}
    today = datetime.now(UTC).date()
    items = api.wd.fetch_items(sorted(gold))
    places = {t.code: t for t in api.territories if t.code}
    things: list[Thing] = []
    for qid, item in items.items():
        facts = body_facts(item, ORIGIN)
        things.append(
            Thing(
                label(item),
                places[gold[qid]["country"]],
                names=[f["value"] for f in facts.get("alias", [])],
                details=[f"description: {f['value']}" for f in facts["description"][:2]]
                if "description" in facts
                else [],
                token=qid,
            )
        )
    lines: Mapping[str, Sequence[str]] = evidence(api, items, today)
    report = csv.DictWriter(out, COLUMNS)
    report.writeheader()
    counts: Counter[str] = Counter(missing=len(gold.keys() - items.keys()))
    for found in aligner.align_things("bodies", things, lines):
        expected = gold[found.thing.token]["body_type"] or None
        row = {
            "qid": found.thing.token,
            "label": found.thing.label,
            "territory": found.thing.territory.label,
            "expected": expected or "",
        }
        if isinstance(found.answer, Failure):
            outcome, row["reason"] = "failed", str(found.answer.error)
        else:
            row |= {
                "pick": found.answer.code or "",
                "confidence": found.answer.confidence,
                "reason": found.answer.reason,
            }
            if found.certain == expected:
                outcome = "right"
            else:
                outcome = "WRONG" if found.certain else "left open"
        row["written"] = outcome
        counts[outcome] += 1
        report.writerow(row)
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=DEFAULT_MODEL, help="pydantic_ai model")
    parser.add_argument("--output", type=Path, help="CSV report, stdout by default")
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("eval", help="Replay the bodies of known type")
    align = modes.add_parser("align", help="Type bodies, a dry run by default")
    align.add_argument("country", type=str.lower, help="Country code, such as de")
    align.add_argument("--limit", type=int)
    align.add_argument("--write", action="store_true", help="Write to cadre")
    align.add_argument(
        "--batch",
        action="store_true",
        help="Ask at half the price; run again later to collect the picks",
    )
    args = parser.parse_args()
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required to read bodies")
    logging.basicConfig(level=logging.INFO)
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    batch = getattr(args, "batch", False)
    with (
        session(False) as api,
        Inference(api.service.cache, batch=batch) as llm,
        csv_stream(args.output) as stream,
    ):
        aligner = Aligner(api.client, llm, args.model)
        if args.mode == "eval":
            counts = run_eval(api, aligner, read_gold(), stream)
        else:
            if args.country not in countries(api.territories):
                parser.error(f"Not a country in cadre: {args.country}")
            areas = areas_for(country_root(args.country), api.territories)
            ids = {area.id for area in areas.values()}
            today = datetime.now(UTC).date()
            counts = run_align(api, aligner, ids, args.limit, args.write, stream, today)
        log.info("%s: %s", args.mode, dict(counts))


if __name__ == "__main__":
    main()
