"""Give offices a position type, choosing from cadre's whole catalogue."""

from collections import Counter
from collections.abc import Hashable, Iterable, Sequence
from dataclasses import dataclass
from itertools import batched
from pathlib import Path
from typing import Literal

from cadet import BodyType, PositionType
from pepkit.llm import Check, Failure, Inference, Question, Task
from pydantic import BaseModel
from pydantic_ai.settings import ModelSettings

PROMPT = Path(__file__).with_name("types.md")
SETTINGS = ModelSettings(max_tokens=8_000)
AT_ONCE = 20


class Typed(BaseModel):
    """The type of one listed office."""

    number: int
    code: str
    confidence: Literal["low", "medium", "high"]
    reason: str


class Types(BaseModel):
    offices: list[Typed]


@dataclass(frozen=True)
class Subject[K: Hashable]:
    """Something to type: an office from the articles or a position in cadre."""

    key: K
    # Subjects of one scope are asked about together, as they explain each other.
    scope: str
    title: str
    quotes: Sequence[str] = ()


def describe(kind: PositionType | BodyType) -> str:
    text = f"* {kind.code}: {kind.label}. {kind.description or ''}".rstrip()
    return f"{text} Examples: {'; '.join(kind.examples)}" if kind.examples else text


def typing(model: str, types: Iterable[PositionType]) -> Task[Types]:
    """Describe the choice of a type. The catalogue is in the instructions.

    cadre's search for types finds none or the wrong ones for many titles, and the whole
    catalogue is short enough to read.
    """
    catalogue = "\n".join(describe(t) for t in sorted(types, key=lambda t: t.code))
    prompt = f"{PROMPT.read_text(encoding='utf-8')}\n{catalogue}\n"
    return Task("wikipedia_types", prompt, Types, model, SETTINGS)


def assign[K: Hashable](
    llm: Inference,
    task: Task[Types],
    subjects: Iterable[Subject[K]],
    codes: Iterable[str],
) -> dict[K, Typed]:
    """Return the type of each subject. One the model failed on is missing."""
    scopes: dict[str, list[Subject[K]]] = {}
    for subject in subjects:
        scopes.setdefault(subject.scope, []).append(subject)
    known = frozenset(codes)
    asked: dict[str, tuple[Subject[K], ...]] = {}
    questions: list[Question[Types]] = []
    for scope, members in scopes.items():
        for n, batch in enumerate(batched(members, AT_ONCE)):
            id = f"{scope} #{n}"
            asked[id] = batch
            prompt = f"{scope}\n\n# Offices\n\n" + "\n".join(
                f"{i}. {_line(s)}" for i, s in enumerate(batch, 1)
            )
            questions.append(Question(id, prompt, _complete(len(batch), known)))
    found = {}
    for answer in llm.ask_all(task, questions):
        if not isinstance(answer, Failure):
            for typed in answer.output.offices:
                found[asked[answer.id][typed.number - 1].key] = typed
    return found


def _line(subject: Subject[Hashable]) -> str:
    quotes = "".join(f"\n   Quote: {' '.join(q.split())}" for q in subject.quotes)
    return subject.title + quotes


def _complete(size: int, codes: frozenset[str]) -> Check[Types]:
    def check(output: Types) -> str | None:
        used = Counter(t.number for t in output.offices)
        if used != Counter(range(1, size + 1)):
            return f"Give each number from 1 to {size} exactly once"
        if unknown := sorted({t.code for t in output.offices} - codes):
            return f"These are not codes of the codebook: {unknown}"
        return None

    return check
