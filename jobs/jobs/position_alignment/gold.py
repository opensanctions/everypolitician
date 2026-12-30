"""Verdicts on positions, kept to measure reconcile and the prompt against."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

from jobs.position_alignment.context import PositionContext

GOLD = Path(__file__).with_name("data") / "gold.jsonl"


class Verdict(BaseModel):
    """The type a person says a position has, or null when no type fits it."""

    context: PositionContext
    code: str | None
    labelled_at: datetime


def append(path: Path, verdict: Verdict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(verdict.model_dump_json() + "\n")


def read(path: Path) -> list[Verdict]:
    """Read the verdicts, the latest one winning for a position labelled twice."""
    if not path.exists():
        return []
    latest: dict[str, Verdict] = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                verdict = Verdict.model_validate_json(line)
                latest[verdict.context.ref] = verdict
    return list(latest.values())


@dataclass
class Outcome:
    """One verdict replayed: the reconciled candidates and the model's pick."""

    ref: str
    label: str
    gold: str | None
    candidates: list[str]
    pick: str | None

    @property
    def rank(self) -> int | None:
        if self.gold is None or self.gold not in self.candidates:
            return None
        return self.candidates.index(self.gold) + 1


@dataclass
class Metrics:
    """How reconcile and the model did over a set of replayed verdicts."""

    typed: int = 0
    untyped: int = 0
    found_at: dict[int, int] = field(default_factory=dict)
    found: int = 0
    rank_sum: int = 0
    correct: int = 0
    abstained: int = 0
    misses: list[Outcome] = field(default_factory=list)

    def recall(self, k: int) -> float:
        return self.found_at.get(k, 0) / self.typed if self.typed else 0.0

    @property
    def mean_rank(self) -> float:
        return self.rank_sum / self.found if self.found else 0.0

    @property
    def accuracy(self) -> float:
        return self.correct / self.found if self.found else 0.0

    @property
    def abstention(self) -> float:
        return self.abstained / self.untyped if self.untyped else 0.0


def measure(outcomes: Iterable[Outcome], ks: Iterable[int]) -> Metrics:
    """Score replayed verdicts.

    Recall@k is over verdicts with a type. Accuracy is over those whose type reconcile
    found, so it measures the model apart from reconcile. Abstention is the share of
    no-fit verdicts the model left without a type.
    """
    ks = sorted(set(ks))
    metrics = Metrics(found_at={k: 0 for k in ks})
    for outcome in outcomes:
        if outcome.gold is None:
            metrics.untyped += 1
            if outcome.pick is None:
                metrics.abstained += 1
            else:
                metrics.misses.append(outcome)
            continue
        metrics.typed += 1
        rank = outcome.rank
        if rank is not None:
            metrics.found += 1
            metrics.rank_sum += rank
            for k in ks:
                if rank <= k:
                    metrics.found_at[k] += 1
            if outcome.pick == outcome.gold:
                metrics.correct += 1
                continue
        metrics.misses.append(outcome)
    return metrics


def lines(metrics: Metrics) -> Iterator[str]:
    """Write the metrics as a short plain-text report."""
    yield f"verdicts: {metrics.typed} typed, {metrics.untyped} no fit"
    recall = ", ".join(f"@{k} {metrics.recall(k):.0%}" for k in metrics.found_at)
    yield f"reconcile recall: {recall}; mean rank {metrics.mean_rank:.1f}"
    yield f"pick accuracy: {metrics.accuracy:.0%} of {metrics.found} found"
    yield f"abstention on no fit: {metrics.abstention:.0%} of {metrics.untyped}"
    for miss in metrics.misses:
        if miss.gold is None:
            where = "no fit"
        elif miss.rank is None:
            where = f"{miss.gold}, not found"
        else:
            where = f"{miss.gold} at rank {miss.rank}"
        yield f"  miss {miss.ref} {miss.label!r}: gold {where}, pick {miss.pick}"
