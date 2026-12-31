"""Align positions without a type to a position type: reconcile ranks, a model picks."""

import argparse
import csv
import logging
import os
import sys
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from itertools import batched, islice
from pathlib import Path
from typing import TextIO

from cadet import CadreClient, NotFound, Position
from pepkit import Cache
from pepkit.cadre.territories import with_subdivisions
from pepkit.llm import Choice, Failure, Inference, Pending, Task

from jobs.position_alignment.context import Lookup, PositionContext, parse_ref
from jobs.position_alignment.decide import (
    DEFAULT_MODEL,
    Case,
    alignment,
    candidates,
    decide,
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
from jobs.position_alignment.seed import PATHS, read_seeds, run_seed

REPORTS = Path(__file__).with_name("data") / "reports"
RECALL_AT = (1, 5)
NONE = "none"
TERRITORY_HELP = "Territory id or rigour code, its subdivisions included"

log = logging.getLogger("jobs.position_alignment")


def queue(
    client: CadreClient, territories: set[int] | None, skip: set[str]
) -> Iterator[Position]:
    """Yield the positions without a type, leaving out those already labelled."""
    # A country can have too many territories for one query string.
    batches = [None] if territories is None else batched(sorted(territories), 200)
    for batch in batches:
        ids = None if batch is None else list(batch)
        for position in client.all_positions(territory=ids, aligned=False):
            if not {f"{r.namespace}:{r.key}" for r in position.records} & skip:
                yield position


def gather(
    client: CadreClient, lookup: Lookup, positions: Iterable[Position], k: int
) -> dict[str, Case]:
    """Collect what the model needs to know about each position, by its ref."""
    always = stubs(lookup.position_types)
    contexts = (lookup.context(position) for position in positions)
    return {c.ref: Case(c, candidates(client, c, k, always)) for c in contexts}


def run_train(
    client: CadreClient,
    llm: Inference,
    task: Task[Choice],
    k: int,
    limit: int,
    territories: set[int] | None,
    gold: Path,
    out: TextIO,
) -> None:
    """Print the context, candidates and pick for unaligned positions not yet labelled."""
    lookup = Lookup(client)
    skip = {v.context.ref for v in read(gold)}
    positions = islice(queue(client, territories, skip), limit)
    cases = gather(client, lookup, positions, k)
    answers = {a.id: a for a in decide(llm, task, lookup, cases.values())}
    for ref, case in cases.items():
        ctx, answer = case.context, answers[ref]
        pick = None if isinstance(answer, Failure) else answer.output
        print(f"── {ref}  {ctx.label}", file=out)
        print(f"   territory: {' < '.join(ctx.territory)} ({ctx.level})", file=out)
        if ctx.body:
            print(f"   body: {ctx.body} [{ctx.body_type or 'untyped'}]", file=out)
        for note in ctx.body_notes:
            print(f"   body description: {note}", file=out)
        for note in ctx.notes:
            print(f"   description: {note}", file=out)
        for name in ctx.names:
            print(f"   name: {name.value} [{name.lang or '-'}]", file=out)
        for rank, hit in enumerate(case.hits, 1):
            mark = "*" if pick and hit.code == pick.code else " "
            print(
                f"  {mark}{rank:>2}. {hit.code:<32} {hit.score:>7.3f}  {hit.label}",
                file=out,
            )
        if isinstance(answer, Failure):
            print(f"   failed: {answer.error}", file=out)
        else:
            code = answer.output.code or NONE
            print(
                f"   pick: {code} ({answer.output.confidence}) {answer.output.reason}",
                file=out,
            )
            print(
                f"   label: python -m jobs.position_alignment label {ref} {code}",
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
    client: CadreClient,
    llm: Inference,
    task: Task[Choice],
    k: int,
    gold: Path,
    out: TextIO,
) -> None:
    """Replay the verdicts against the current reconcile index, prompt and model."""
    lookup = Lookup(client)
    always = stubs(lookup.position_types)
    verdicts = {v.context.ref: v for v in read(gold)}
    cases = {
        ref: Case(v.context, candidates(client, v.context, k, always))
        for ref, v in verdicts.items()
    }
    answers = {a.id: a for a in decide(llm, task, lookup, cases.values())}
    outcomes = []
    leaked = failed = 0
    for ref, verdict in verdicts.items():
        answer = answers[ref]
        if isinstance(answer, Failure):
            failed += 1
            continue
        codes = [h.code for h in cases[ref].hits]
        label = verdict.context.label
        outcomes.append(Outcome(ref, label, verdict.code, codes, answer.output.code))
        try:
            if client.get_position(parse_ref(ref)).position_type_code:
                leaked += 1
        except NotFound:
            pass
    for line in lines(measure(outcomes, (*RECALL_AT, k))):
        print(line, file=out)
    print(f"aligned in cadre, so in the type index: {leaked}", file=out)
    if failed:
        print(f"no answer from the model, left out: {failed}", file=out)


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
    client: CadreClient, ctx: PositionContext, decision: Choice, note: str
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
    llm: Inference,
    task: Task[Choice],
    k: int,
    limit: int | None,
    territories: set[int] | None,
    write: bool,
    out: TextIO,
) -> None:
    """Decide unaligned positions, writing the high-confidence picks with `write`.

    Picks are written and reported as they arrive, so an interrupted run keeps them.
    """
    lookup = Lookup(client)
    report = csv.DictWriter(out, COLUMNS)
    report.writeheader()
    # Writes take positions out of the unaligned listing and shift its pages, so the
    # queue is read in full before the first write.
    positions = islice(queue(client, territories, set()), limit)
    cases = gather(client, lookup, positions, k)
    for answer in decide(llm, task, lookup, cases.values()):
        case = cases[answer.id]
        ctx = case.context
        row = {
            "ref": ctx.ref,
            "label": ctx.label,
            "territory": " < ".join(ctx.territory),
            "body": ctx.body or "",
            "candidates": " ".join(h.code for h in case.hits),
        }
        if isinstance(answer, Failure):
            outcome = "waiting" if isinstance(answer, Pending) else "failed"
            report.writerow({**row, "written": outcome, "reason": str(answer.error)})
            continue
        decision = answer.output
        written = apply(client, ctx, decision, task.note) if write else "dry run"
        report.writerow(
            {
                **row,
                "pick": decision.code or "",
                "confidence": decision.confidence,
                "written": written,
                "reason": decision.reason,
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
    train.add_argument("--territory", help=TERRITORY_HELP)
    label = modes.add_parser("label", help="Record the type a position should have")
    label.add_argument("ref", help="Record ref of the position, namespace:key")
    label.add_argument("code", help=f"Position type code, or {NONE}")
    modes.add_parser("eval", help="Replay the labelled positions")
    align = modes.add_parser("align", help="Align positions, a dry run by default")
    align.add_argument("--limit", type=int)
    align.add_argument("--territory", help=TERRITORY_HELP)
    align.add_argument("--write", action="store_true", help="Write to cadre")
    align.add_argument(
        "--batch",
        action="store_true",
        help="Ask at half the price; run again later to collect the picks",
    )
    align.add_argument("--output", type=Path, help="CSV report path")
    seed = modes.add_parser("seed", help="Align the seed positions and bodies")
    seed.add_argument("--write", action="store_true", help="Write to cadre")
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
        if args.mode == "seed":
            for resource in PATHS:
                seeds = list(read_seeds(resource))
                counts = run_seed(client, resource, seeds, args.write)
                dry = "" if args.write else "dry run, "
                print(f"{dry}{resource}: {dict(counts)}")
            return
        task = alignment(args.model)
        territories = None
        if getattr(args, "territory", None):
            ref = int(args.territory) if args.territory.isdigit() else args.territory
            root = client.get_territory(ref).id
            active = (t for t in client.all_territories() if t.status == "active")
            territories = with_subdivisions(root, active)
        k = args.candidates
        batch = getattr(args, "batch", False)
        with Cache() as cache, Inference(cache, batch=batch) as llm:
            if args.mode == "train":
                run_train(
                    client, llm, task, k, args.limit, territories, args.gold, sys.stdout
                )
            elif args.mode == "eval":
                run_eval(client, llm, task, k, args.gold, sys.stdout)
            else:
                stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
                path = args.output or REPORTS / f"align-{stamp}.csv"
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("w", encoding="utf-8", newline="") as fh:
                    run_align(
                        client, llm, task, k, args.limit, territories, args.write, fh
                    )
                log.info("Report written to %s", path)


if __name__ == "__main__":
    main()
