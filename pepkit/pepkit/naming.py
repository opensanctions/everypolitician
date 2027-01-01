"""Give positions English names that a reader would recognise."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from rigour.text.scripts import text_scripts

from pepkit.llm import Answer, Failure, Inference, Question, Task

# Whether a title was given by the source, or supplied by the model.
type Basis = Literal["source", "knowledge"]


@dataclass(frozen=True, kw_only=True)
class Fragments:
    """What a source says about one position that needs a name."""

    # The caller's handle for matching the answer.
    id: str
    # In any language, the most telling first.
    titles: tuple[str, ...]
    # The titles are the caller's words for a kind of role, such as "Director" for a
    # Wikidata property. The model may then use the real title, if it is certain of it.
    generic: bool = False
    # Names of the body, with the English one first if there is one.
    body: tuple[str, ...] = ()
    territory: str | None = None
    # Further facts to read, such as "Description: French learned society".
    details: tuple[str, ...] = ()


class PositionName(BaseModel):
    name: str = Field(min_length=1)
    basis: Basis
    reason: str


def naming_task(model: str) -> Task[PositionName]:
    """Return the task behind `name_positions`, whose `note` goes in the audit log."""
    folder = Path(__file__).parent
    files = ("naming.md", "naming_rules.md", "naming_generic.md")
    text = "".join((folder / name).read_text(encoding="utf-8") for name in files)
    return Task("name_positions", text, PositionName, model)


def name_positions(
    llm: Inference, model: str, positions: Iterable[Fragments]
) -> Iterator[Answer[PositionName] | Failure]:
    """Name positions from a title in another language, or from a role and a body.

    Reach for it when a source has no English name for a position. Names of bodies are
    only translated if they describe the body. A `basis` of `knowledge` marks a title
    that the source doesn't have, and is worth a review.
    """
    questions = [Question(p.id, _prompt(p), _in_latin) for p in positions]
    return llm.ask_all(naming_task(model), questions)


def _prompt(position: Fragments) -> str:
    kind = "Kind of role" if position.generic else "Title"
    lines = [f"{kind}: {title}" for title in position.titles]
    lines += [f"Body: {name}" for name in position.body[:1]]
    lines += [f"Body is also named: {name}" for name in position.body[1:]]
    if position.territory:
        lines.append(f"Territory: {position.territory}")
    return "\n".join([*lines, *position.details])


def _in_latin(output: PositionName) -> str | None:
    if text_scripts(output.name) == {"Latin"}:
        return None
    return f"{output.name!r} is not in Latin script; translate or romanise all of it."
