"""Align positions without a type to a position type: reconcile ranks, a model picks."""

import argparse
import csv
import logging
import os
import sys
from collections.abc import Iterator
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path
from typing import TextIO

from cadet import CadreClient, NotFound, Position

from jobs.position_alignment.context import Lookup, PositionContext, parse_ref
from jobs.position_alignment.decide import (
    DEFAULT_MODEL,
    Aligner,
    Decision,
    aligner,
    candidates,
    decide,
    prompt_hash,
    stubs,
)
from jobs.position_alignment.gold import (
    GOLD,
    Outcome,
    Verdict,
    append,
    lines,
    measure,
    read,
)

REPORTS = Path(__file__).with_name("data") / "reports"
RECALL_AT = (1, 5)
NONE = "none"

log = logging.getLogger("jobs.position_alignment")


def queue(
    client: CadreClient, territory: int | None, skip: set[str]
) -> Iterator[Position]:
    """Yield the positions without a type, leaving out those already labelled."""
    for position in client.all_positions(territory=territory, aligned=False):
        if not {f"{r.namespace}:{r.key}" for r in position.records} & skip:
            yield position


def run_train(
    client: CadreClient,
    agent: Aligner,
    k: int,
    limit: int,
    territory: int | None,
    gold: Path,
    out: TextIO,
) -> None:
    """Print the context, candidates and pick for unaligned positions not yet labelled."""
    lookup = Lookup(client)
    always = stubs(lookup.position_types)
    skip = {v.context.ref for v in read(gold)}
    for position in islice(queue(client, territory, skip), limit):
        ctx = lookup.context(position)
        hits = candidates(client, ctx, k, always)
        decision = decide(agent, ctx, hits, lookup.body_types, lookup.position_types)
        print(f"── {ctx.ref}  {ctx.label}", file=out)
        print(f"   territory: {' < '.join(ctx.territory)} ({ctx.level})", file=out)
        if ctx.body:
            print(f"   body: {ctx.body} [{ctx.body_type or 'untyped'}]", file=out)
        for note in ctx.body_notes:
            print(f"   body description: {note}", file=out)
        for note in ctx.notes:
            print(f"   description: {note}", file=out)
        for name in ctx.names:
            print(f"   name: {name.value} [{name.lang or '-'}]", file=out)
        for rank, hit in enumerate(hits, 1):
            mark = "*" if hit.code == decision.code else " "
            print(
                f"  {mark}{rank:>2}. {hit.code:<32} {hit.score:>7.3f}  {hit.label}",
                file=out,
            )
        print(
            f"   pick: {decision.code or NONE} ({decision.confidence}) {decision.reason}",
            file=out,
        )
        print(
            f"   label: python -m jobs.position_alignment label {ctx.ref} "
            f"{decision.code or NONE}",
            file=out,
        )
        print(file=out)


def run_label(client: CadreClient, ref: str, code: str, gold: Path) -> Verdict:
    """Record the type a position should have, or `none`, with its context."""
    type_code = None if code == NONE else code
    if type_code is not None:
        client.get_position_type(type_code)
    position = client.get_position(parse_ref(ref))
    ctx = Lookup(client).context(position).model_copy(update={"ref": ref})
    verdict = Verdict(context=ctx, code=type_code, labelled_at=datetime.now(UTC))
    append(gold, verdict)
    return verdict


def run_eval(
    client: CadreClient, agent: Aligner, k: int, gold: Path, out: TextIO
) -> None:
    """Replay the verdicts against the current reconcile index, prompt and model."""
    lookup = Lookup(client)
    always = stubs(lookup.position_types)
    outcomes = []
    leaked = 0
    for verdict in read(gold):
        ctx = verdict.context
        hits = candidates(client, ctx, k, always)
        decision = decide(agent, ctx, hits, lookup.body_types, lookup.position_types)
        outcomes.append(
            Outcome(
                ctx.ref, ctx.label, verdict.code, [h.code for h in hits], decision.code
            )
        )
        try:
            if client.get_position(parse_ref(ctx.ref)).position_type_code:
                leaked += 1
        except NotFound:
            pass
    for line in lines(measure(outcomes, (*RECALL_AT, k))):
        print(line, file=out)
    print(f"aligned in cadre, so in the type index: {leaked}", file=out)


COLUMNS = [
    "ref",
    "label",
    "territory",
    "body",
    "pick",
    "confidence",
    "written",
    "reason",
    "candidates",
]


def apply(
    client: CadreClient, ctx: PositionContext, decision: Decision, note: str
) -> str:
    """Write a high-confidence pick to a position still without a type."""
    if decision.code is None or decision.confidence != "high":
        return "no"
    ref = parse_ref(ctx.ref)
    current = client.get_position(ref).position_type_code
    if current is not None:
        log.info("%s was aligned to %s meanwhile", ctx.ref, current)
        return "aligned meanwhile"
    client.write(
        "positions",
        ref,
        {
            "position_type_code": decision.code,
            "audit": {"note": f"{note}: {decision.reason}"},
        },
    )
    return "yes"


def run_align(
    client: CadreClient,
    agent: Aligner,
    k: int,
    limit: int | None,
    territory: int | None,
    write: bool,
    note: str,
    out: TextIO,
) -> None:
    """Decide unaligned positions, writing the high-confidence picks with `write`."""
    lookup = Lookup(client)
    always = stubs(lookup.position_types)
    report = csv.DictWriter(out, COLUMNS)
    report.writeheader()
    # Writes take positions out of the unaligned listing and shift its pages, so the
    # queue is read in full before the first write.
    for position in list(islice(queue(client, territory, set()), limit)):
        ctx = lookup.context(position)
        hits = candidates(client, ctx, k, always)
        decision = decide(agent, ctx, hits, lookup.body_types, lookup.position_types)
        written = apply(client, ctx, decision, note) if write else "dry run"
        report.writerow(
            {
                "ref": ctx.ref,
                "label": ctx.label,
                "territory": " < ".join(ctx.territory),
                "body": ctx.body or "",
                "pick": decision.code or "",
                "confidence": decision.confidence,
                "written": written,
                "reason": decision.reason,
                "candidates": " ".join(h.code for h in hits),
            }
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=DEFAULT_MODEL, help="pydantic_ai model")
    parser.add_argument("--candidates", type=int, default=10, metavar="K")
    parser.add_argument("--gold", type=Path, default=GOLD)
    modes = parser.add_subparsers(dest="mode", required=True)
    train = modes.add_parser("train", help="Print picks for unlabelled positions")
    train.add_argument("--limit", type=int, default=20)
    train.add_argument("--territory", help="Territory id or rigour code")
    label = modes.add_parser("label", help="Record the type a position should have")
    label.add_argument("ref", help="Record ref of the position, namespace:key")
    label.add_argument("code", help=f"Position type code, or {NONE}")
    modes.add_parser("eval", help="Replay the labelled positions")
    align = modes.add_parser("align", help="Align positions, a dry run by default")
    align.add_argument("--limit", type=int)
    align.add_argument("--territory", help="Territory id or rigour code")
    align.add_argument("--write", action="store_true", help="Write to cadre")
    align.add_argument("--output", type=Path, help="CSV report path")
    args = parser.parse_args()
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required to read positions")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    with CadreClient() as client:
        if args.mode == "label":
            verdict = run_label(client, args.ref, args.code, args.gold)
            print(f"{verdict.context.ref} {verdict.context.label!r}: {args.code}")
            return
        agent = aligner(args.model)
        territory = None
        if getattr(args, "territory", None):
            ref = int(args.territory) if args.territory.isdigit() else args.territory
            territory = client.get_territory(ref).id
        if args.mode == "train":
            run_train(
                client,
                agent,
                args.candidates,
                args.limit,
                territory,
                args.gold,
                sys.stdout,
            )
        elif args.mode == "eval":
            run_eval(client, agent, args.candidates, args.gold, sys.stdout)
        else:
            stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
            path = args.output or REPORTS / f"align-{stamp}.csv"
            path.parent.mkdir(parents=True, exist_ok=True)
            note = f"position_alignment {args.model} prompt {prompt_hash()}"
            with path.open("w", encoding="utf-8", newline="") as fh:
                run_align(
                    client,
                    agent,
                    args.candidates,
                    args.limit,
                    territory,
                    args.write,
                    note,
                    fh,
                )
            log.info("Report written to %s", path)


if __name__ == "__main__":
    main()
