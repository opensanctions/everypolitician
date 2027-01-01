"""Candidates from reconcile and the model that picks one of them."""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from cadet import BodyType, CadreClient, PositionType, PositionTypeHit
from pepkit.llm import Answer, Choice, Failure, Inference, Shortlist, Task, pick_all

from jobs.position_alignment.context import Lookup, PositionContext

DEFAULT_MODEL = "anthropic:claude-sonnet-5-5"
PROMPT = Path(__file__).with_name("prompt.md")

# A name search rarely finds these bodyless types.
STUBS = ("not_a_position", "honour", "unclassified", "other_position")


@dataclass(frozen=True)
class Case:
    """A position and the types reconcile ranked for it."""

    context: PositionContext
    hits: list[PositionTypeHit]


def alignment(model: str = DEFAULT_MODEL) -> Task[Choice]:
    """Describe the choice of a type for a position, by a pydantic_ai model name."""
    prompt = PROMPT.read_text(encoding="utf-8")
    return Task("position_alignment", prompt, Choice, model)


def candidates(
    client: CadreClient,
    ctx: PositionContext,
    k: int,
    types: Mapping[str, PositionType],
) -> list[PositionTypeHit]:
    """Rank the position types for a position by its names, then add those it may miss.

    A name search can leave out the one type that fits a position's body, so all types
    for the body's own type are offered, and the stubs.
    """
    hits = client.reconcile_position_types(names=ctx.queries(), limit=k).results
    found = {h.code for h in hits}
    own = [
        code
        for code, t in types.items()
        if ctx.body_type and t.body_type_code == ctx.body_type
    ]
    return hits + [
        PositionTypeHit.model_validate({**types[code].model_dump(), "score": 0.0})
        for code in (*own, *STUBS)
        if code not in found
    ]


def render(
    ctx: PositionContext,
    hits: list[PositionTypeHit],
    body_types: Mapping[str, BodyType],
    position_types: Mapping[str, PositionType],
) -> str:
    """Write the position and its candidates as the model's prompt."""

    def body_type(code: str | None) -> str:
        if code is None:
            return "none"
        known = body_types.get(code)
        return f"{code} ({known.label})" if known else code

    lines = ["# Position", "", f"Label: {ctx.label}"]
    lines += [
        f"Name: {n.value}" + (f" [{n.lang}]" if n.lang else "") for n in ctx.names
    ]
    lines += [f"Description: {note}" for note in ctx.notes]
    lines.append(f"Territory: {' < '.join(ctx.territory)} (level: {ctx.level})")
    lines += [f"Territory description: {note}" for note in ctx.territory_notes]
    if ctx.body:
        lines.append(f"Body: {ctx.body}, body type: {body_type(ctx.body_type)}")
        lines += [f"Body description: {note}" for note in ctx.body_notes]
    else:
        lines.append("Body: none known")
    lines.append(f"Status: {ctx.status}")
    codes = [ctx.body_type, *(h.body_type_code for h in hits)]
    described = [body_types[c] for c in dict.fromkeys(codes) if c and c in body_types]
    lines += ["", "# Body types", ""]
    lines += [f"- {t.code} ({t.label}): {t.description or ''}" for t in described]
    # A missing search hit alone cannot establish that a role is other_position.
    remaining = sorted(position_types.keys() - {h.code for h in hits})
    if remaining:
        lines += ["", "# Other codes (reference only)", ", ".join(remaining)]
    lines += ["", "# Candidates", ""]
    for hit in hits:
        lines += [
            f"## {hit.code}",
            f"Label: {hit.label}",
            f"Body type: {body_type(hit.body_type_code)}",
            f"Role: {hit.role}",
        ]
        if hit.description:
            lines.append(f"Description: {hit.description}")
        if hit.examples:
            lines.append(f"Examples: {'; '.join(hit.examples)}")
        lines.append("")
    return "\n".join(lines)


def decide(
    llm: Inference, task: Task[Choice], lookup: Lookup, cases: Iterable[Case]
) -> Iterator[Answer[Choice] | Failure]:
    """Ask the model for a candidate per case; the answers carry the context's ref."""
    return pick_all(
        llm,
        task,
        (
            Shortlist(
                case.context.ref,
                render(
                    case.context, case.hits, lookup.body_types, lookup.position_types
                ),
                [h.code for h in case.hits],
            )
            for case in cases
        ),
    )
