"""Give bodies and positions that cadre already holds a type."""

from collections.abc import Iterable, Iterator, Mapping, Sequence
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

    def align(
        self,
        resource: Resource,
        ids: Iterable[int],
        evidence: Mapping[str, Sequence[str]] | None = None,
    ) -> Iterator[Alignment]:
        """Yield an alignment for each thing in cadre, as the answers arrive.

        `evidence` has lines for a model to read that cadre doesn't hold, by id.
        """
        return self.align_things(resource, self.world.load(resource, ids), evidence)

    def align_things(
        self,
        resource: Resource,
        things: Iterable[Thing],
        evidence: Mapping[str, Sequence[str]] | None = None,
    ) -> Iterator[Alignment]:
        """Align things that needn't be in cadre, such as the cases of an evaluation.

        The token of each has to tell it from the others.
        """
        types = (
            self.world.body_types if resource == "bodies" else self.world.position_types
        )
        task = self.task(resource)
        by_token = {t.token: t for t in things}
        shortlists = (
            Shortlist(
                token, self._prompt(thing, (evidence or {}).get(token, ())), types
            )
            for token, thing in by_token.items()
        )
        for answer in pick_all(self.llm, task, shortlists):
            result = answer if isinstance(answer, Failure) else answer.output
            alignment = Alignment(by_token[answer.id], result)
            if alignment.thing.type_code is None:
                alignment.thing.type_code = alignment.certain
            yield alignment

    def task(self, resource: Resource) -> Task[Choice]:
        prompt = instructions("align", f"{resource}_types")
        prompt += self.world.list_types(resource)
        return Task(f"align_{resource}", prompt, Choice, self.model)

    def _prompt(self, thing: Thing, evidence: Sequence[str]) -> str:
        heading = self.world.heading(Scope(thing.territory, thing.body))
        shown = self.world.describe(replace(thing, type_code=None))
        return "\n".join([heading, "", "# To align", "", shown, *evidence])
