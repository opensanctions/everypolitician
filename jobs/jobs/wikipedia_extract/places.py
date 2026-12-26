"""Find the cadre territories that the articles' place names stand for."""

from collections.abc import Iterable
from functools import cache
from pathlib import Path

from cadet import CadreClient, NotFound, Territory
from pepkit.llm import Choice, Failure, Inference, Shortlist, Task, pick_all
from rigour.territories import lookup_territory

from jobs.wikipedia_extract.extract import Held, fold

PROMPT = Path(__file__).with_name("places.md")
# Hits to offer from the country itself, where most places lie, and from everywhere.
AT_HOME, ANYWHERE = 10, 5
# cadre's code for what no territory holds.
GLOBAL = "zz"

# A name can stand for different places, so it is settled for each person.
type Mention = tuple[str, str]


def placement(model: str) -> Task[Choice]:
    prompt = PROMPT.read_text(encoding="utf-8")
    return Task("wikipedia_places", prompt, Choice, model)


class Places:
    """The territory each person's place names stand for.

    `settle` works them out for a whole run; `of` then looks one up. A name that stays
    open has no territory, and an office there can't be written.
    """

    def __init__(self, client: CadreClient, country: str) -> None:
        self.client = client
        self.home = client.get_territory(country)
        self.everywhere = client.get_territory(GLOBAL)
        self.territory = cache(client.get_territory)
        self.settled: dict[Mention, Territory] = {}

    def of(self, person: str, name: str | None) -> Territory | None:
        return self.settled.get((person, name)) if name else None

    def settle(
        self, llm: Inference, task: Task[Choice], tenures: Iterable[Held]
    ) -> None:
        """Look the names up, and have a model choose where that isn't clear."""
        offices: dict[Mention, list[str]] = {}
        for held in tenures:
            t = held.tenure
            names = {t.territory, t.body.territory if t.body else None}
            for name in names - {None, ""}:
                line = f"{t.title}: {' […] '.join(t.quotes)}"
                offices.setdefault((held.key, str(name)), []).append(line)
        shortlists = []
        open_: dict[str, tuple[Mention, dict[str, Territory]]] = {}
        for mention, lines in sorted(offices.items()):
            name = mention[1]
            known, hits = self._search(name)
            if known is not None:
                self.settled[mention] = known
                continue
            id = " ".join(mention)
            open_[id] = mention, hits
            shortlists.append(Shortlist(id, self._render(name, lines, hits), [*hits]))
        for answer in pick_all(llm, task, shortlists):
            if isinstance(answer, Failure) or answer.output.confidence == "low":
                continue
            if code := answer.output.code:
                mention, hits = open_[answer.id]
                self.settled[mention] = hits[code]

    @cache  # noqa: B019  # lives as long as the run
    def _search(self, name: str) -> tuple[Territory | None, dict[str, Territory]]:
        """Return the territory if the name leaves no choice, and the candidates."""
        home = self.client.reconcile_territories(
            [name], territory=[self.home.id], limit=AT_HOME
        ).results
        known = self._by_rigour(name)
        # Rabat and Victoria are towns in Malta, and better known elsewhere.
        rivals = {t.id for t in home if fold(t.label) == fold(name)}
        if known is not None and rivals <= {known.id}:
            return known, {}
        anywhere = self.client.reconcile_territories([name], limit=ANYWHERE).results
        found: list[Territory] = [*home, *([known] if known else []), *anywhere]
        return None, {str(t.id): t for t in found}

    def _by_rigour(self, name: str) -> Territory | None:
        found = lookup_territory(name)
        if found is None:
            return None
        try:
            return self.territory(found.code)
        except NotFound:
            return None

    def _render(self, name: str, lines: list[str], hits: dict[str, Territory]) -> str:
        parts = [f"# Place\n\nName: {name}", f"Country read about: {self.home.label}"]
        parts += ["Offices:", *(f"- {line}" for line in lines[:5])]
        parts += ["", "# Candidates", ""]
        for id, t in hits.items():
            within = self.territory(t.parent_id).label if t.parent_id else "none"
            parts.append(f"- {id}: {t.label} ({t.level.value}, within: {within})")
        return "\n".join(parts)
