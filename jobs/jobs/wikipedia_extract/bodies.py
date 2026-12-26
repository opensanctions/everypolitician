"""Turn the body names of a whole country into institutions, and find them in cadre."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cache
from itertools import islice
from pathlib import Path
from typing import Literal, get_args

from cadet import Body as CadreBody
from cadet import BodyType as CadreBodyType
from cadet import CadreClient, Rank, Territory
from pepkit.llm import (
    Check,
    Choice,
    Failure,
    Inference,
    Question,
    Shortlist,
    Task,
    pick_all,
)
from pydantic import BaseModel, Field
from pydantic_ai.settings import ModelSettings

from jobs.wikipedia_extract.catalogue import describe
from jobs.wikipedia_extract.country import Country
from jobs.wikipedia_extract.extract import BodyType, Held, fold
from jobs.wikipedia_extract.places import GLOBAL, Places

MERGE_PROMPT = Path(__file__).with_name("bodies.md")
MATCH_PROMPT = Path(__file__).with_name("match.md")
# The answer lists every institution of a country at once.
MERGE_SETTINGS = ModelSettings(max_tokens=20_000)
# Up to so many, all of a territory's bodies are offered: a search can miss the right one.
FEW = 60
SEARCHED = 15


@dataclass
class Mention:
    """A body name in one territory, however many tenures use it."""

    name: str
    territory: Territory | None
    types: Counter[str] = field(default_factory=Counter)
    titles: Counter[str] = field(default_factory=Counter)

    @property
    def key(self) -> tuple[str, int | None]:
        return mention_key(self.name, self.territory)


class Institution(BaseModel):
    """What some of the listed names stand for."""

    name: str
    type: BodyType
    permanent: bool
    # Of several countries, so that no single territory fits.
    international: bool
    reason: str
    mentions: list[int] = Field(min_length=1)


class Institutions(BaseModel):
    institutions: list[Institution]


@dataclass
class Merged:
    """An institution, with its names and what becomes of it in cadre.

    `match` is in cadre, `new` would be created, `check` needs a person to decide. One
    that is `not permanent` is no body: its offices stand without one.
    """

    institution: Institution
    mentions: list[Mention]
    territory: Territory | None
    status: Literal["match", "new", "check", "not permanent"]
    match: CadreBody | None = None
    note: str = ""


def mention_key(name: str, territory: Territory | None) -> tuple[str, int | None]:
    return fold(name), territory.id if territory else None


def merging(model: str, types: Iterable[CadreBodyType]) -> Task[Institutions]:
    """Describe the sorting of names, with what cadre's body types mean."""
    codes = get_args(BodyType)
    known = sorted((t for t in types if t.code in codes), key=lambda t: t.code)
    catalogue = "\n".join(describe(t) for t in known)
    prompt = f"{MERGE_PROMPT.read_text(encoding='utf-8')}\n{catalogue}\n"
    return Task("wikipedia_bodies", prompt, Institutions, model, MERGE_SETTINGS)


def matching(model: str) -> Task[Choice]:
    prompt = MATCH_PROMPT.read_text(encoding="utf-8")
    return Task("wikipedia_match", prompt, Choice, model)


def collect(tenures: Iterable[Held], places: Places) -> list[Mention]:
    """List the distinct body names, in an order that doesn't depend on the answers'."""
    found: dict[tuple[str, int | None], Mention] = {}
    for held in sorted(tenures, key=lambda h: h.key):
        if (body := held.tenure.body) is None:
            continue
        mention = Mention(body.name, places.of(held.key, body.territory))
        mention = found.setdefault(mention.key, mention)
        mention.types[body.type] += 1
        mention.titles[held.tenure.title] += 1
    return sorted(found.values(), key=lambda m: (fold(m.name), str(m.key)))


def merge(
    llm: Inference,
    task: Task[Institutions],
    country: Country,
    mentions: list[Mention],
    everywhere: Territory,
) -> list[Merged]:
    """Have a model sort the names into institutions, seeing all of them at once.

    An international one without a territory goes to `everywhere`, as cadre has no body
    without a territory.
    """
    if not mentions:
        return []
    lines = [f"# Country: {country.code}", "", country.notes.strip(), "", "# Names", ""]
    for n, m in enumerate(mentions, 1):
        place = m.territory.label if m.territory else "none"
        titles = "; ".join(t for t, _ in m.titles.most_common(3))
        lines.append(
            f"{n}. {m.name} | {', '.join(m.types)} | territory: {place} | "
            f"{m.types.total()} offices, such as: {titles}"
        )
    question = Question(country.code, "\n".join(lines), covers(mentions))
    merged = []
    for found in llm.ask(task, question).output.institutions:
        own = [mentions[n - 1] for n in found.mentions]
        places: Counter[int] = Counter()
        for m in own:
            if m.territory:
                places[m.territory.id] += m.types.total()
        by_id = {m.territory.id: m.territory for m in own if m.territory}
        elsewhere = everywhere if found.international else None
        merged.append(
            Merged(
                found,
                own,
                by_id[places.most_common(1)[0][0]] if places else elsewhere,
                "new" if found.permanent else "not permanent",
            )
        )
    return merged


def covers(mentions: list[Mention]) -> Check[Institutions]:
    """Accept an answer that uses each mention once and invents no names."""

    def check(output: Institutions) -> str | None:
        used = Counter(n for i in output.institutions for n in i.mentions)
        wanted = set(range(1, len(mentions) + 1))
        if unknown := sorted(used.keys() - wanted):
            return f"These numbers are not in the list: {unknown}"
        if missing := sorted(wanted - used.keys()):
            return f"These numbers are in no institution: {missing}"
        if twice := sorted(n for n, count in used.items() if count > 1):
            return f"These numbers are used more than once: {twice}"
        for i in output.institutions:
            if i.name not in {mentions[n - 1].name for n in i.mentions}:
                return f"{i.name!r} is not one of the names of its mentions"
        return None

    return check


class Known:
    """The bodies cadre holds, as candidates for an institution."""

    def __init__(self, client: CadreClient) -> None:
        self.client = client
        self.describe = cache(self._describe)
        self.territory = cache(client.get_territory)
        self.all_in = cache(self._all_in)

    def _all_in(self, territory_id: int) -> list[CadreBody]:
        bodies = self.client.all_bodies(territory=territory_id)
        return list(islice(bodies, FEW + 1))

    def candidates(self, merged: Merged) -> dict[str, CadreBody]:
        found: list[CadreBody] = []
        place = merged.territory
        # An international body may be filed under the country it sits in.
        within = [place.id] if place and place.code != GLOBAL else None
        if within:
            found = self.all_in(within[0])
        if not within or len(found) > FEW:
            names = [m.name for m in merged.mentions]
            hits = self.client.reconcile_bodies(names, territory=within, limit=SEARCHED)
            found = [*hits.results]
        return {str(b.id): b for b in found}

    def _describe(self, body_id: int) -> str:
        body = self.client.get_body(body_id)
        facts = body.facts
        names = [
            f.value
            for prop in ("name", "alias")
            for f in facts.get(prop, [])
            if f.rank != Rank.deprecated and f.value != body.label
        ]
        also = f"; also: {'; '.join(list(dict.fromkeys(names))[:8])}" if names else ""
        positions = self.client.all_positions(body=body.id)
        offices = "; ".join(p.label for p in islice(positions, 5))
        place = self.territory(body.territory_id).label
        return (
            f"{body.id}: {body.label} (type: {body.body_type_code or 'none'}, "
            f"territory: {place}{also}{'; positions: ' + offices if offices else ''})"
        )


def match(
    llm: Inference, task: Task[Choice], known: Known, merged: list[Merged]
) -> None:
    """Record on each permanent institution which cadre body it is, if any."""
    asked = {m.institution.name + f" #{n}": m for n, m in enumerate(merged)}
    asked = {id: m for id, m in asked.items() if m.institution.permanent}
    offered = {id: known.candidates(m) for id, m in asked.items()}
    shortlists = (
        Shortlist(id, _render(m, known, offered[id]), [*offered[id]])
        for id, m in asked.items()
    )
    for answer in pick_all(llm, task, shortlists):
        m = asked[answer.id]
        if isinstance(answer, Failure):
            m.status, m.note = "check", str(answer.error)
            continue
        m.note = answer.output.reason
        if answer.output.code:
            m.match = offered[answer.id][answer.output.code]
            m.status = "check" if answer.output.confidence == "low" else "match"
    taken = Counter(m.match.id for m in merged if m.match)
    for m in merged:
        if m.match and taken[m.match.id] > 1:
            m.status = "check"
            m.note = f"Another institution matches the same body. {m.note}"
        elif m.status == "new" and m.territory is None:
            m.status, m.note = "check", "cadre needs a territory for a body."


def _render(merged: Merged, known: Known, candidates: dict[str, CadreBody]) -> str:
    place = merged.territory.label if merged.territory else "none known"
    lines = ["# Institution", "", f"Name: {merged.institution.name}"]
    lines += [f"Also named: {m.name}" for m in merged.mentions]
    lines += [f"Type: {merged.institution.type}", f"Territory: {place}"]
    lines += ["", "# Bodies in the database", ""]
    lines += [f"- {known.describe(body.id)}" for body in candidates.values()]
    return "\n".join(lines)
