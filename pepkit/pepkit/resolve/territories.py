"""Settle which territories a source's place names mean."""

from collections.abc import Iterable
from pathlib import Path

from cadet import NotFound, Territory
from rigour.territories import lookup_territory

from pepkit.keys import clean, make_key
from pepkit.llm import Choice, Failure, Inference, Shortlist, Task, pick_all
from pepkit.parallel import parallel_map
from pepkit.resolve.evidence import BodyMention, Mention, OfficeMention, Source
from pepkit.resolve.world import World

# Hits to offer from the source's own country, where most places lie, and from anywhere.
AT_HOME, ANYWHERE = 10, 5
LINES = 5

# A name can stand for different places, but not when talking about one subject.
type Place = tuple[str, str]


class Territories:
    """The territories that place names stand for.

    Nothing is created here. A name that isn't certain stays without a territory, as
    everything placed there would be false.
    """

    def __init__(
        self, world: World, llm: Inference, model: str, source: Source
    ) -> None:
        self.world = world
        self.llm = llm
        prompt = Path(__file__).with_name("territories.md").read_text(encoding="utf-8")
        if source.guidance:
            prompt += f"\n## About this source\n\n{source.guidance.strip()}\n"
        self.task = Task("resolve_territories", prompt, Choice, model)

    def settle(
        self, mentions: Iterable[Mention], home: Territory | None
    ) -> dict[Place, Territory]:
        """Look the names up, and have a model choose where that isn't clear."""
        lines: dict[Place, list[str]] = {}
        for mention in mentions:
            if isinstance(mention.territory, str) and mention.territory.strip():
                place = place_of(mention)
                lines.setdefault(place, []).append(_line(mention))
        names = sorted({name for _, name in lines})
        searched = dict(
            zip(
                names, parallel_map(lambda n: self._search(n, home), names), strict=True
            )
        )
        settled: dict[Place, Territory] = {}
        shortlists = []
        asked: dict[str, tuple[Place, dict[str, Territory]]] = {}
        for place in sorted(lines):
            known, hits = searched[place[1]]
            if known is not None:
                settled[place] = known
                continue
            id = make_key(*place)
            asked[id] = place, hits
            prompt = self._prompt(place[1], lines[place], hits, home)
            shortlists.append(Shortlist(id, prompt, [*hits]))
        for answer in pick_all(self.llm, self.task, shortlists):
            if isinstance(answer, Failure) or answer.output.confidence != "high":
                continue
            if code := answer.output.code:
                place, hits = asked[answer.id]
                settled[place] = hits[code]
        return settled

    def _search(
        self, name: str, home: Territory | None
    ) -> tuple[Territory | None, dict[str, Territory]]:
        """Return the territory if the name leaves no choice, and the candidates."""
        find = self.world.client.reconcile_territories
        near: list[Territory] = []
        if home is not None:
            near += find([name], territory=[home.id], limit=AT_HOME).results
        known = self._by_rigour(name)
        # Rabat and Victoria are towns in Malta, and better known elsewhere.
        rivals = {t.id for t in near if clean(t.label) == clean(name)}
        if known is not None and rivals <= {known.id}:
            return known, {}
        near += [known] if known else []
        near += find([name], limit=ANYWHERE).results
        return None, {str(t.id): t for t in near}

    def _by_rigour(self, name: str) -> Territory | None:
        found = lookup_territory(name)
        if found is None:
            return None
        try:
            return self.world.client.get_territory(found.code)
        except NotFound:
            return None

    def _prompt(
        self,
        name: str,
        lines: list[str],
        hits: dict[str, Territory],
        home: Territory | None,
    ) -> str:
        parts = ["# Place", "", f"Name: {name}"]
        if home is not None:
            parts.append(f"The source is about: {home.label}")
        parts += ["Named for:", *(f"- {line}" for line in lines[:LINES])]
        parts += ["", "# Candidates", ""]
        parts += [f"- {id}: {self.world.chain(t)}" for id, t in hits.items()]
        return "\n".join(parts)


def place_of(mention: Mention) -> Place:
    return mention.subject, str(mention.territory)


def _line(mention: Mention) -> str:
    text = mention.text if isinstance(mention, BodyMention | OfficeMention) else ""
    return ": ".join(
        [text, *([" […] ".join(mention.quotes)] if mention.quotes else [])]
    )
