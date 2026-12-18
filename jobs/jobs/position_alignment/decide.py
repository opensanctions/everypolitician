"""Candidates from reconcile and the model that picks one of them."""

import hashlib
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Literal

from cadet import BodyType, CadreClient, PositionType, PositionTypeHit
from pydantic import BaseModel, Field
from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.models import Model

from jobs.position_alignment.context import PositionContext

DEFAULT_MODEL = "anthropic:claude-sonnet-5-5"
PROMPT = Path(__file__).with_name("prompt.md")

Confidence = Literal["low", "medium", "high"]

# A name search rarely finds these bodyless types.
STUBS = ("not_a_position", "honour", "unclassified", "other_position")


class Decision(BaseModel):
    code: str | None = Field(
        description="The code of the chosen candidate, or null when none fits."
    )
    confidence: Confidence
    reason: str = Field(description="One sentence, citing the words that decide it.")


Aligner = Agent[frozenset[str], Decision]


def prompt_hash() -> str:
    """Name the prompt version, so a report says which prompt made its decisions."""
    return hashlib.sha256(PROMPT.read_bytes()).hexdigest()[:8]


def aligner(model: Model | str = DEFAULT_MODEL) -> Aligner:
    """Build the agent that picks a candidate type for a position, or none."""
    agent: Aligner = Agent(
        model,
        output_type=Decision,
        deps_type=frozenset[str],
        instructions=PROMPT.read_text(encoding="utf-8"),
        defer_model_check=True,
    )

    @agent.output_validator
    def among_candidates(ctx: RunContext[frozenset[str]], out: Decision) -> Decision:
        if out.code is not None and out.code not in ctx.deps:
            raise ModelRetry(f"{out.code!r} is not a candidate; pick one or null.")
        return out

    return agent


def stubs(types: Mapping[str, PositionType]) -> list[PositionTypeHit]:
    """Include the stub types regardless of their search scores."""
    return [
        PositionTypeHit.model_validate({**types[code].model_dump(), "score": 0.0})
        for code in STUBS
    ]


def candidates(
    client: CadreClient,
    ctx: PositionContext,
    k: int,
    always: Sequence[PositionTypeHit] = (),
) -> list[PositionTypeHit]:
    """Rank the position types for a position by its names, then add `always`."""
    hits = client.reconcile_position_types(names=ctx.queries(), limit=k).results
    found = {h.code for h in hits}
    return hits + [h for h in always if h.code not in found]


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
    agent: Aligner,
    ctx: PositionContext,
    hits: list[PositionTypeHit],
    body_types: Mapping[str, BodyType],
    position_types: Mapping[str, PositionType],
) -> Decision:
    """Ask the model for a candidate; without candidates there is nothing to pick."""
    if not hits:
        return Decision(
            code=None, confidence="high", reason="Reconcile found no types."
        )
    result = agent.run_sync(
        render(ctx, hits, body_types, position_types),
        deps=frozenset(h.code for h in hits),
    )
    return result.output
