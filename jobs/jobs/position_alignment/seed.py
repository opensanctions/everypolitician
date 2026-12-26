"""Seed the position types with hand-picked positions, so reconcile has examples."""

import csv
import logging
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from cadet import CadreClient, NotFound, RecordRef
from pepkit.refdata import refdata_path
from pydantic import BaseModel

SEEDS = "position_seeds.csv"
NOTE = "position_alignment seed, picked by hand"

log = logging.getLogger("jobs.position_alignment")


class Seed(BaseModel):
    """A Wikidata position whose type a person is sure of."""

    qid: str
    position_type: str
    label: str


def read_seeds(path: Path | None = None) -> Iterator[Seed]:
    with (path or refdata_path(SEEDS)).open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            yield Seed.model_validate(row)


def run_seed(client: CadreClient, seeds: list[Seed], write: bool) -> Counter[str]:
    """Align the seeds cadre holds, leaving any type a position already has.

    A type cadre lacks fails the run before the first write.
    """
    known = {t.code for t in client.all_position_types()}
    if unknown := {s.position_type for s in seeds} - known:
        raise ValueError(f"Position types not in cadre: {', '.join(sorted(unknown))}")
    counts: Counter[str] = Counter()
    for seed in seeds:
        ref = RecordRef(namespace="wikidata", key=seed.qid)
        try:
            current = client.get_position(ref).position_type_code
        except NotFound:
            log.info("%s %s is not in cadre", seed.qid, seed.label)
            counts["missing"] += 1
            continue
        if current == seed.position_type:
            counts["unchanged"] += 1
        elif current is not None:
            log.warning(
                "%s %s is %s in cadre, not %s",
                seed.qid,
                seed.label,
                current,
                seed.position_type,
            )
            counts["conflict"] += 1
        else:
            if write:
                data = {
                    "position_type_code": seed.position_type,
                    "audit": {"note": NOTE},
                }
                client.write("positions", ref, data)
            counts["aligned"] += 1
    return counts
