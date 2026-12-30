"""Give bodies and positions that cadre already holds a type."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from typing import Literal

from cadet import CadreClient

from pepkit.llm import Choice, Failure, Inference, Shortlist, Task, pick_all
from pepkit.resolve.evidence import Scope, Thing
from pepkit.resolve.world import World, instructions

type Resource = Literal["bodies", "positions"]


@dataclass(frozen=True)
class Alignment:
    """The type a model sees for a thing, or why there is no answer."""

    thing: Thing
    answer: Choice | Failure

    @property
    def certain(self) -> str | None:
        """Return the type if it can be stored without a review."""
        if isinstance(self.answer, Failure) or self.answer.confidence != "high":
            return None
        return self.answer.code


class Aligner:
    """Choose types for what is in cadre, from every type cadre has.

    Use it for things that came without a type, such as those from Wikidata. Align bodies
    before the positions in them: a certain type of a body is shown with its positions,
    even before it is stored. A type that a thing already has isn't shown, so the answers
    can be measured against known ones.
    """

    def __init__(self, client: CadreClient, llm: Inference, model: str) -> None:
        self.world = World(client)
        self.llm = llm
        self.model = model

    def align(self, resource: Resource, ids: Iterable[int]) -> Iterator[Alignment]:
        """Yield an alignment for each thing, as the answers arrive."""
        types = (
            self.world.body_types if resource == "bodies" else self.world.position_types
        )
        task = self.task(resource)
        things = {str(t.id): t for t in self.world.load(resource, ids)}
        shortlists = (
            Shortlist(id, self._prompt(thing), types) for id, thing in things.items()
        )
        for answer in pick_all(self.llm, task, shortlists):
            result = answer if isinstance(answer, Failure) else answer.output
            alignment = Alignment(things[answer.id], result)
            if alignment.thing.type_code is None:
                alignment.thing.type_code = alignment.certain
            yield alignment

    def task(self, resource: Resource) -> Task[Choice]:
        prompt = instructions("align", f"{resource}_types")
        prompt += self.world.list_types(resource)
        return Task(f"align_{resource}", prompt, Choice, self.model)

    def _prompt(self, thing: Thing) -> str:
        heading = self.world.heading(Scope(thing.territory, thing.body))
        shown = self.world.describe(replace(thing, type_code=None))
        return f"{heading}\n\n# To align\n\n{shown}"
