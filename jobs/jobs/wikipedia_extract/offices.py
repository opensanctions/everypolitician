"""Sort the titles of a whole country into offices, and find them in cadre."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cache
from itertools import islice
from pathlib import Path
from typing import Literal

from cadet import CadreClient, Rank, Territory
from cadet import Position as CadrePosition
from pepkit.llm import Check, Failure, Inference, Question, Task
from pepkit.parallel import parallel_map
from pydantic import BaseModel, Field
from pydantic_ai.settings import ModelSettings

from jobs.wikipedia_extract.bodies import Merged, mention_key
from jobs.wikipedia_extract.catalogue import Subject, Typed
from jobs.wikipedia_extract.country import Country
from jobs.wikipedia_extract.extract import Held, fold
from jobs.wikipedia_extract.places import GLOBAL, Places

PROMPT = Path(__file__).with_name("offices.md")
SETTINGS = ModelSettings(max_tokens=20_000)
# Up to so many, all of a territory's positions are offered: a search can miss the right
# one.
FEW = 150
SEARCHED = 40
# More titles than this are split by type, at the risk of two offices for one.
AT_ONCE = 80
CONFIDENCE = {"low": 1, "medium": 2, "high": 3}

type Key = tuple[str, int | None, str]


@dataclass
class Title:
    """A title in one territory and institution, however many tenures use it."""

    title: str
    territory: Territory | None
    institution: Merged | None
    # The body as the articles name it, also where it is not permanent.
    within: str
    tenures: list[Held] = field(default_factory=list)
    typed: Typed | None = None

    @property
    def key(self) -> Key:
        return fold(self.title), *self.scope

    @property
    def scope(self) -> tuple[int | None, str]:
        return self.territory.id if self.territory else None, self.within

    def heading(self) -> str:
        """Say where the title belongs, for a prompt about its whole scope."""
        place = self.territory.label if self.territory else "not known"
        lines = [f"Territory: {place}"]
        if self.institution is None:
            return "\n".join([*lines, "Institution: none given"])
        found = self.institution.institution
        lines.append(f"Institution: {found.name} (type: {found.type})")
        if not found.permanent:
            lines.append(
                "The database will not hold this institution, so the office's name has to "
                "include it."
            )
        return "\n".join(lines)


class Office(BaseModel):
    """What some of the listed titles stand for."""

    name: str = Field(min_length=1)
    mentions: list[int] = Field(min_length=1)
    position: int | None
    doubles: list[int]
    confidence: Literal["low", "medium", "high"]
    reason: str


class Offices(BaseModel):
    offices: list[Office]


@dataclass
class Placed:
    """An office, with its titles and what becomes of it in cadre.

    `match` is in cadre, `mint` would be created, `check` needs a person to decide.
    """

    office: Office
    titles: list[Title]
    status: Literal["match", "mint", "check"]
    match: CadrePosition | None = None
    type_code: str | None = None
    type_confidence: str = ""
    note: str = ""

    @property
    def territory(self) -> Territory | None:
        return self.titles[0].territory

    @property
    def body(self) -> Merged | None:
        """The institution, if it is or becomes a body."""
        found = self.titles[0].institution
        return found if found and found.institution.permanent else None

    @property
    def size(self) -> int:
        return sum(len(t.tenures) for t in self.titles)


def sorting(model: str) -> Task[Offices]:
    prompt = PROMPT.read_text(encoding="utf-8")
    return Task("wikipedia_offices", prompt, Offices, model, SETTINGS)


def titles(
    tenures: Iterable[Held], places: Places, merged: Iterable[Merged]
) -> list[Title]:
    """List the distinct titles, in an order that doesn't depend on the answers'.

    An office in an international institution lies where the institution does, although
    articles often name the country that a member represents.
    """
    by_key = {mention.key: m for m in merged for mention in m.mentions}
    found: dict[Key, Title] = {}
    for held in sorted(tenures, key=lambda h: (h.key, h.tenure.title)):
        t = held.tenure
        territory = places.of(held.key, t.territory)
        institution = None
        if t.body:
            place = places.of(held.key, t.body.territory)
            institution = by_key.get(mention_key(t.body.name, place))
        home = institution.territory if institution else None
        if home and (territory is None or home.code == GLOBAL):
            territory = home
        within = institution.institution.name if institution else ""
        title = Title(t.title, territory, institution, within)
        found.setdefault(title.key, title).tenures.append(held)
    return sorted(found.values(), key=lambda t: (t.within, str(t.scope), t.key))


def subjects(found: Iterable[Title]) -> list[Subject[Key]]:
    """Ask for the types of titles, with a quote from each of two people."""
    return [
        Subject(
            t.key, t.heading(), t.title, [h.tenure.quotes[0] for h in t.tenures[:2]]
        )
        for t in found
    ]


class Positions:
    """The positions cadre holds, as candidates for an office."""

    def __init__(self, client: CadreClient) -> None:
        self.client = client
        self.all_in = cache(self._all_in)
        self.body = cache(client.get_body)
        self.territory = cache(client.get_territory)
        self.names: dict[int, list[str]] = {}
        # What the articles' offices were typed by, for positions cadre has no type for.
        self.hints: dict[int, Typed] = {}

    def _all_in(self, territory_id: int) -> list[CadrePosition]:
        found = self.client.all_positions(territory=territory_id)
        return list(islice(found, FEW + 1))

    def candidates(self, group: list[Title]) -> list[CadrePosition]:
        """Return what an office of the group could be.

        Its type only orders them: types are guesses on both sides.
        """
        place, institution = group[0].territory, group[0].institution
        found: dict[int, CadrePosition] = {}
        if place is not None:
            held = self.all_in(place.id)
            if len(held) <= FEW:
                found = {p.id: p for p in held}
            else:
                names = [t.title for t in group][:AT_ONCE]
                for hit in self.client.reconcile_positions(
                    names, territory=[place.id], limit=SEARCHED
                ).results:
                    found[hit.id] = hit
        if place is not None and institution and not place.is_country:
            # A diocese or court of a region can be filed under the country.
            found |= {p.id: p for p in self.above(place)}
        if institution and institution.match:
            inside = self.client.all_positions(body=institution.match.id)
            found |= {p.id: p for p in islice(inside, FEW)}
        codes = {t.typed.code for t in group if t.typed}
        return sorted(
            found.values(), key=lambda p: (self.type_of(p) not in codes, p.id)
        )

    def above(self, place: Territory) -> list[CadrePosition]:
        while place.parent_id is not None and not place.is_country:
            place = self.territory(place.parent_id)
        held = self.all_in(place.id)
        return held if place.is_country and len(held) <= FEW else []

    def type_of(self, position: CadrePosition) -> str | None:
        hint = self.hints.get(position.id)
        return position.position_type_code or (hint.code if hint else None)

    def load(self, found: Iterable[CadrePosition]) -> None:
        """Read the other names of positions, which lists don't have."""
        new = {p.id: p for p in found if p.id not in self.names}
        for detail in parallel_map(self.client.get_position, sorted(new), workers=8):
            values = [
                f.value
                for prop in ("name", "alias")
                for f in detail.facts.get(prop, [])
                if f.rank != Rank.deprecated and f.value != detail.label
            ]
            self.names[detail.id] = list(dict.fromkeys(values))[:6]

    def describe(self, position: CadrePosition) -> str:
        parts = [position.label]
        if also := self.names.get(position.id):
            parts.append(f"also: {'; '.join(also)}")
        if position.body_id:
            parts.append(f"body: {self.body(position.body_id).label}")
        if position.status.value != "active":
            parts.append(position.status.value)
        return " | ".join(parts)

    def subjects(self, groups: Iterable[list[Title]]) -> list[Subject[int]]:
        """Ask for the types of the candidates that have none."""
        found = {}
        for group in groups:
            place = group[0].territory
            for p in self.candidates(group):
                if p.position_type_code is None and p.id not in found:
                    scope = f"Territory: {place.label if place else 'not known'}"
                    found[p.id] = Subject(p.id, scope, self.describe(p))
        return [found[id] for id in sorted(found)]


def scopes(found: Iterable[Title]) -> list[list[Title]]:
    """Group the titles of one territory and institution, as only these can be one office."""
    groups: dict[tuple[int | None, str], list[Title]] = {}
    for title in found:
        groups.setdefault(title.scope, []).append(title)
    return list(groups.values())


def split(group: list[Title]) -> list[list[Title]]:
    """Break up a scope that is too long for one question, keeping types together."""
    if len(group) <= AT_ONCE:
        return [group]
    by_type: dict[str, list[Title]] = {}
    for title in group:
        by_type.setdefault(title.typed.code if title.typed else "", []).append(title)
    parts: list[list[Title]] = []
    small: list[Title] = []
    for _, members in sorted(by_type.items(), key=lambda item: item[0]):
        if len(members) > AT_ONCE // 2:
            parts.append(members)
        elif len(small) + len(members) > AT_ONCE:
            parts.append(small)
            small = members
        else:
            small = small + members
    return [*parts, small] if small else parts


def place(
    llm: Inference,
    task: Task[Offices],
    country: Country,
    positions: Positions,
    found: Iterable[Title],
) -> list[Placed]:
    """Have a model sort the titles into offices and pick a cadre position for each."""
    asked: dict[str, tuple[list[Title], dict[int, CadrePosition]]] = {}
    questions = []
    for scope in scopes(found):
        for n, group in enumerate(split(scope)):
            offered = {p.id: p for p in positions.candidates(group)}
            positions.load(offered.values())
            id = f"{group[0].heading()} #{n}"
            asked[id] = group, offered
            prompt = _render(country, group, offered, positions)
            questions.append(Question(id, prompt, covers(len(group), set(offered))))
    placed = []
    for answer in llm.ask_all(task, questions):
        group, offered = asked[answer.id]
        if isinstance(answer, Failure):
            error = str(answer.error)
            placed += [_unplaced(title, error) for title in group]
            continue
        placed += [_placed(office, group, offered) for office in answer.output.offices]
    placed.sort(key=lambda p: (-p.size, p.office.name, str(p.titles[0].scope)))
    review(placed, positions)
    return placed


def covers(size: int, ids: set[int]) -> Check[Offices]:
    """Accept an answer that uses each title once and only positions on offer."""

    def check(output: Offices) -> str | None:
        used = Counter(n for o in output.offices for n in o.mentions)
        wanted = set(range(1, size + 1))
        if unknown := sorted(used.keys() - wanted):
            return f"These numbers are not in the list: {unknown}"
        if missing := sorted(wanted - used.keys()):
            return f"These numbers are in no office: {missing}"
        if twice := sorted(n for n, count in used.items() if count > 1):
            return f"These numbers are used more than once: {twice}"
        picks = Counter(o.position for o in output.offices if o.position is not None)
        named = picks.keys() | {d for o in output.offices for d in o.doubles}
        if unknown := sorted(named - ids):
            return f"These positions are not in the database: {unknown}"
        if twice := sorted(id for id, count in picks.items() if count > 1):
            return f"These positions are given to several offices: {twice}"
        return None

    return check


def _unplaced(title: Title, error: str) -> Placed:
    office = Office(
        name=title.title,
        mentions=[1],
        position=None,
        doubles=[],
        confidence="low",
        reason="",
    )
    return Placed(office, [title], "check", note=error)


def _placed(
    office: Office, group: list[Title], offered: dict[int, CadrePosition]
) -> Placed:
    own = [group[n - 1] for n in office.mentions]
    code, confidence = agree(own)
    found = Placed(
        office, own, "mint", type_code=code, type_confidence=confidence, note=""
    )
    if office.position is not None:
        found.match, found.status = offered[office.position], "match"
    if office.confidence == "low":
        found.status = "check"
    return found


def agree(own: list[Title]) -> tuple[str | None, str]:
    """Settle an office's type from its titles'; high only if they all agree."""
    weights: Counter[str] = Counter()
    best: dict[str, str] = {}
    for title in own:
        if title.typed:
            code, sure = title.typed.code, title.typed.confidence
            weights[code] += len(title.tenures) * CONFIDENCE[sure]
            best[code] = max(best.get(code, "low"), sure, key=lambda c: CONFIDENCE[c])
    if not weights:
        return None, ""
    code = min(weights, key=lambda c: (-weights[c], c))
    confidence = best[code]
    if len(weights) > 1 and confidence == "high":
        confidence = "medium"
    return code, confidence


def review(placed: list[Placed], positions: Positions) -> None:
    """Send what the answers can't settle to a person."""

    def key(p: Placed) -> tuple[str, int | None, str]:
        body = p.body.institution.name if p.body else ""
        return fold(p.office.name), p.territory.id if p.territory else None, body

    minted = Counter(key(p) for p in placed if p.match is None)
    # Offices in an institution by territory and type, which a title without one may mean.
    inside = {
        (p.territory.id, p.type_code)
        for p in placed
        if p.territory and p.titles[0].within
    }
    types: dict[int, set[str]] = {}
    for p in placed:
        if p.match and p.type_code:
            types.setdefault(p.match.id, set()).add(p.type_code)
    for p in placed:
        notes = [p.note] if p.note else []
        if p.match:
            own = positions.type_of(p.match)
            if own and p.type_code and own != p.type_code:
                notes.append(f"The position looks like {own}")
            if len(types.get(p.match.id, ())) > 1:
                notes.append("Offices of different types match this position")
        elif p.territory is None:
            p.status = "check"
            notes.append("cadre needs a territory for a position")
        elif minted[key(p)] > 1:
            p.status = "check"
            notes.append("Another new office has the same name")
        elif (
            not p.titles[0].within
            and "." in (p.type_code or "")
            and (p.territory.id, p.type_code) in inside
        ):
            p.status = "check"
            notes.append("May be an office of the same type in an institution")
        if p.office.doubles:
            doubles = ", ".join(str(d) for d in p.office.doubles)
            notes.append(f"Doubles in cadre: {doubles}")
        p.note = ". ".join(notes)


def _render(
    country: Country,
    group: list[Title],
    offered: dict[int, CadrePosition],
    positions: Positions,
) -> str:
    lines = [f"# Country: {country.code}", "", country.notes.strip(), ""]
    lines += [group[0].heading(), "", "# Titles", ""]
    for n, title in enumerate(group, 1):
        code = title.typed.code if title.typed else "none"
        lines.append(
            f"{n}. {title.title} | type: {code} | {len(title.tenures)} tenures"
        )
    lines += ["", "# Positions in the database", ""]
    for id, p in offered.items():
        hint = positions.type_of(p) or "none"
        lines.append(f"* {id}: {positions.describe(p)} | type: {hint}")
    return "\n".join(lines if offered else [*lines, "none"])
