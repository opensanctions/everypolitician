"""Seed the types with known positions and bodies, so reconcile has examples."""

import csv
import logging
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Literal

from cadet import BodyType, CadreClient, NotFound, PositionType, RecordRef
from pepkit.refdata import refdata_path
from pydantic import BaseModel

Seeded = Literal["position", "body"]
PATHS: dict[Seeded, str] = {"position": "positions", "body": "bodies"}
NOTE = "position_alignment seed"

log = logging.getLogger("jobs.position_alignment")


class Seed(BaseModel):
    """A Wikidata position or body whose type is known."""

    qid: str
    type: str
    label: str


def read_seeds(resource: Seeded, path: Path | None = None) -> Iterator[Seed]:
    path = path or refdata_path(f"{resource}_seeds.csv")
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            yield Seed(qid=row["qid"], type=row[f"{resource}_type"], label=row["label"])


def current_type(client: CadreClient, resource: Seeded, ref: RecordRef) -> str | None:
    if resource == "position":
        return client.get_position(ref).position_type_code
    return client.get_body(ref).body_type_code


def run_seed(
    client: CadreClient, resource: Seeded, seeds: list[Seed], write: bool
) -> Counter[str]:
    """Align the seeds cadre holds, leaving any type a position or body already has.

    A type cadre lacks fails the run before the first write.
    """
    types: Iterator[PositionType | BodyType] = (
        client.all_position_types()
        if resource == "position"
        else client.all_body_types()
    )
    known = {t.code for t in types}
    if unknown := {s.type for s in seeds} - known:
        raise ValueError(f"Types not in cadre: {', '.join(sorted(unknown))}")
    counts: Counter[str] = Counter()
    for seed in seeds:
        ref = RecordRef(namespace="wikidata", key=seed.qid)
        try:
            current = current_type(client, resource, ref)
        except NotFound:
            log.info("%s %s is not in cadre", seed.qid, seed.label)
            counts["missing"] += 1
            continue
        if current == seed.type:
            counts["unchanged"] += 1
        elif current is not None:
            log.warning(
                "%s %s is %s in cadre, not %s",
                seed.qid,
                seed.label,
                current,
                seed.type,
            )
            counts["conflict"] += 1
        else:
            if write:
                data = {f"{resource}_type_code": seed.type, "audit": {"note": NOTE}}
                client.write(PATHS[resource], ref, data)
            counts["aligned"] += 1
    return counts
