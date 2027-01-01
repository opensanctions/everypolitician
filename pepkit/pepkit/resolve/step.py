"""The moves that bodies and positions share: remember, search, pick, mint."""

from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from itertools import batched

from cadet import BodyType, PositionType, RecordRef
from pydantic import BaseModel, Field
from pydantic_ai.settings import ModelSettings
from rigour.langs import iso_639_alpha3

from pepkit.keys import clean
from pepkit.llm import Check, Failure, Inference, Question, Task
from pepkit.parallel import parallel_map
from pepkit.resolve.evidence import (
    Confidence,
    Decision,
    Name,
    Scope,
    Source,
    Thing,
    Wording,
)
from pepkit.resolve.world import World, instructions

# Wordings to sort at once. Those of a larger scope follow in turn, and see what the
# earlier ones added.
AT_ONCE = 40
PICK_SETTINGS = ModelSettings(max_tokens=20_000)


class OwnName(BaseModel):
    mention: int
    lang: str | None = Field(description="ISO 639-3 code of its language, if clear.")


class Group(BaseModel):
    """Some mentions that mean the same thing."""

    mentions: list[int] = Field(min_length=1)
    candidate: str | None
    confidence: Confidence
    likely: list[str]
    names: list[OwnName]
    reason: str


class Groups(BaseModel):
    groups: list[Group]


class Minted(BaseModel):
    """What a thing that cadre lacks should look like."""

    label: str = Field(min_length=1)
    type: str | None
    type_confidence: Confidence
    reason: str


class Whole(BaseModel):
    """The one of several entries that is the thing they were all taken for."""

    entry: int | None
    confidence: Confidence
    reason: str


@dataclass(eq=False)
class _Lane:
    """One scope on its way through, a chunk at a time."""

    scope: Scope
    chunks: Iterator[tuple[Wording, ...]]
    # What the chunks so far would create, with the decision to add wordings to.
    added: dict[str, Decision] = field(default_factory=dict)


@dataclass(eq=False)
class _Fresh:
    """Something that cadre lacks, as far as the first search and pick can tell."""

    lane: _Lane
    decision: Decision
    # The things in cadre that the model has turned down for it.
    refused: frozenset[int] = frozenset()


class Step[M: Minted](ABC):
    """How one kind of thing is resolved. Bodies and positions fill in the rest."""

    resource: str
    noun: str
    minted: type[M]
    # The files that make up the prompt for something new, the types last.
    mint_prompts: tuple[str, ...]

    def __init__(
        self, world: World, llm: Inference, model: str, source: Source
    ) -> None:
        self.world = world
        self.llm = llm
        self.source = source
        self.picking = Task(
            f"resolve_{self.resource}_pick",
            self._instructions(f"{self.resource}_pick"),
            Groups,
            model,
            PICK_SETTINGS,
        )
        self.model = model

    @cached_property
    def minting(self) -> Task[M]:
        """Ask with every type cadre has, in the instructions that all questions share.

        A search by name misses the right type too often, and a model that isn't offered
        it takes a wrong one.
        """
        prompt = self._instructions(*self.mint_prompts)
        return Task(
            f"resolve_{self.resource}_mint",
            prompt + self.world.list_types(self.resource),
            self.minted,
            self.model,
        )

    @abstractmethod
    def search(self, wording: Wording) -> list[int]:
        """Return the ids of the things in cadre that a wording may mean."""

    @property
    @abstractmethod
    def types(self) -> Mapping[str, BodyType | PositionType]:
        """The types to choose from for a new thing, by code."""

    @abstractmethod
    def settle(self, decision: Decision, scope: Scope, minted: M) -> None:
        """Turn an answer about something new into the thing, or say why not."""

    def run(self, wordings: Iterable[Wording]) -> list[Decision]:
        """Decide what each wording means, asking only about those cadre can't tell."""
        wordings = sorted(wordings, key=lambda w: (clean(w.text), w.key))
        decided: list[Decision] = []
        scopes: dict[object, list[Wording]] = {}
        for wording, thing in zip(
            wordings, parallel_map(self._remember, wordings), strict=True
        ):
            if thing is not None:
                known = Decision("found", [wording], thing, "high", remembered=True)
                decided.append(known)
            else:
                scopes.setdefault(wording.scope.key, []).append(wording)
        lanes = [_Lane(m[0].scope, batched(m, AT_ONCE)) for m in scopes.values()]
        while lanes:
            turn = [(lane, chunk) for lane in lanes if (chunk := next(lane.chunks, ()))]
            lanes = [lane for lane, _ in turn]
            decided += self._round(turn)
        self._contest(decided)
        return decided

    def _contest(self, decisions: list[Decision]) -> None:
        """Leave a thing that several identifiers match to the one that is all of it.

        The rest are narrower, such as the seat for one constituency, and become new.
        """
        claims: dict[int, list[Decision]] = {}
        for decision in decisions:
            thing = decision.thing
            if decision.status != "found" or decision.remembered or thing is None:
                continue
            if thing.id is not None and any(w.identified for w in decision.wordings):
                claims.setdefault(thing.id, []).append(decision)
        contested = {id: rivals for id, rivals in claims.items() if len(rivals) > 1}
        kept = self._wholes(contested)
        fresh: dict[str, _Fresh] = {}
        for id, rivals in contested.items():
            for decision in rivals:
                if decision is kept.get(id):
                    continue
                assert decision.thing is not None
                decision.likely.insert(0, decision.thing)
                decision.thing = None
                decision.status = "new"
                decision.notes.append("Another entry of the source matches the same")
                wording = decision.wordings[0]
                lane = _Lane(wording.scope, iter(()))
                fresh[wording.key] = _Fresh(lane, decision)
        # A second look could bring such a match back.
        self._mint(fresh, look_again=False)

    def _wholes(self, contested: Mapping[int, list[Decision]]) -> dict[int, Decision]:
        """Find the match to keep for each contested thing, if one is certain."""
        task = Task(
            f"resolve_{self.resource}_rivals", instructions("rivals"), Whole, self.model
        )
        questions = [
            Question(str(id), self._rivals_prompt(rivals), _listed(len(rivals)))
            for id, rivals in contested.items()
        ]
        kept: dict[int, Decision] = {}
        for answer in self.llm.ask_all(task, questions):
            if isinstance(answer, Failure):
                continue
            whole = answer.output
            if whole.entry is None or whole.confidence != "high":
                continue
            decision = contested[int(answer.id)][whole.entry - 1]
            decision.reason = "; ".join(filter(None, [decision.reason, whole.reason]))
            decision.by.append(task.note)
            kept[int(answer.id)] = decision
        return kept

    def _remember(self, wording: Wording) -> Thing | None:
        ref = RecordRef(namespace=self.source.namespace, key=wording.key)
        return self.world.held(self.resource, ref)

    def _round(self, turn: list[tuple[_Lane, tuple[Wording, ...]]]) -> list[Decision]:
        """Pick for one chunk of every lane, then mint what is missing."""
        searches = [w for _, chunk in turn for w in chunk]
        hits = dict(
            zip(
                (w.key for w in searches),
                parallel_map(self.search, searches),
                strict=True,
            )
        )
        self.world.load(self.resource, [id for ids in hits.values() for id in ids])
        asked: dict[str, tuple[_Lane, tuple[Wording, ...], dict[str, Thing]]] = {}
        questions = []
        done: list[Decision] = []
        fresh: dict[str, _Fresh] = {}
        for lane, chunk in turn:
            found = self.world.load(
                self.resource, sorted({id for w in chunk for id in hits[w.key]})
            )
            offered = {t.token: t for t in found}
            offered |= {token: d.thing for token, d in lane.added.items() if d.thing}
            if all(w.identified for w in chunk):
                offered = {k: t for k, t in offered.items() if not self._taken(t)}
                if self.source.descriptive and not offered:
                    for wording in chunk:
                        decision = Decision("new", [wording], confidence="high")
                        decision.reason = "Nothing in cadre could be the same"
                        done.append(decision)
                        fresh[wording.key] = _Fresh(lane, decision)
                    continue
            id = f"{self.world.heading(lane.scope)} #{chunk[0].key}"
            asked[id] = lane, chunk, offered
            prompt = self._pick_prompt(lane.scope, chunk, offered.values())
            questions.append(Question(id, prompt, _sorted_out(len(chunk), offered)))
        for answer in self.llm.ask_all(self.picking, questions):
            lane, chunk, offered = asked[answer.id]
            if isinstance(answer, Failure):
                failed = f"The model gave no answer: {answer.error}"
                done.append(Decision("open", list(chunk), notes=[failed]))
                continue
            for decision in (
                self._picked(part, chunk, offered)
                for group in answer.output.groups
                for part in self._apart(group, chunk, offered)
            ):
                if decision.status == "new" and decision.thing is not None:
                    # Something an earlier chunk created, under another name.
                    earlier = lane.added[decision.thing.token]
                    earlier.wordings += decision.wordings
                    earlier.names += decision.names
                    continue
                done.append(decision)
                if decision.status == "new":
                    refused = frozenset(t.id for t in offered.values() if t.id)
                    fresh[decision.wordings[0].key] = _Fresh(lane, decision, refused)
        self._mint(fresh)
        return done

    def _other(self, wording: Wording) -> str | None:
        """Name the records that make a thing another entry of the source."""
        return self.source.namespace if wording.identified else None

    def _taken(self, thing: Thing) -> bool:
        """Tell whether the source already has another entry for a thing."""
        return any(r.namespace == self.source.namespace for r in thing.records)

    def _apart(
        self, group: Group, chunk: Sequence[Wording], offered: dict[str, Thing]
    ) -> list[Group]:
        """Keep the source's own entries apart where a model takes several for one."""
        own = [n for n in sorted(group.mentions) if chunk[n - 1].identified]
        rest = [n for n in group.mentions if n not in own]
        token = group.candidate
        taken = token is not None and self._taken(offered[token])
        if not own or (len(own) == 1 and not taken):
            return [group]
        doubt = {
            "candidate": None,
            "confidence": "medium",
            "likely": list(dict.fromkeys([*([token] if token else []), *group.likely])),
        }
        parts = [([n], doubt) for n in own] + ([(rest, {})] if rest else [])
        return [
            group.model_copy(
                update={
                    **update,
                    "mentions": numbers,
                    "names": [n for n in group.names if n.mention in numbers],
                }
            )
            for numbers, update in parts
        ]

    def _picked(
        self, group: Group, chunk: Sequence[Wording], offered: dict[str, Thing]
    ) -> Decision:
        """Take a pick at its word only if it is certain: a double does less harm."""
        own = [chunk[n - 1] for n in sorted(group.mentions)]
        decision = Decision(
            "new",
            own,
            confidence=group.confidence,
            reason=group.reason,
            names=[
                Name(w.text, _lang(n.lang), w.url)
                for n in group.names
                if (w := chunk[n.mention - 1])
            ],
            likely=[offered[token] for token in group.likely],
            by=[self.picking.note],
        )
        if group.candidate is None:
            return decision
        thing = offered[group.candidate]
        if group.confidence != "high":
            decision.likely.insert(0, thing)
            decision.notes.append("May be a double")
            return decision
        decision.thing = thing
        if thing.id is not None:
            decision.status = "found"
        return decision

    def _mint(self, fresh: dict[str, _Fresh], look_again: bool = True) -> None:
        if not fresh:
            return
        if self.source.descriptive:
            for new in fresh.values():
                self._adopt(new.lane, new.decision)
            return
        check = _typed(self.types.keys())
        questions = [
            Question(key, self._mint_prompt(new.lane.scope, new.decision), check)
            for key, new in fresh.items()
        ]
        minted: dict[str, M] = {}
        for answer in self.llm.ask_all(self.minting, questions):
            if isinstance(answer, Failure):
                decision = fresh[answer.id].decision
                decision.status = "open"
                decision.notes.append(f"The model gave no answer: {answer.error}")
            else:
                minted[answer.id] = answer.output
        for key, output in minted.items():
            decision = fresh[key].decision
            decision.type_guess = output.type
            decision.type_confidence = output.type_confidence if output.type else None
            decision.by.append(self.minting.note)
            self.settle(decision, fresh[key].lane.scope, output)
        if look_again:
            self._look_again(fresh)
        # In the order asked, so that a repeated run numbers the new things alike.
        for _, new in sorted(fresh.items()):
            if new.decision.status == "new":
                self._add(new.lane, new.decision)

    def _look_again(self, fresh: dict[str, _Fresh]) -> None:
        """Compare new things with those in cadre that have the name they were given.

        cadre may know a thing in English only, where a search for the source's own
        wording doesn't find it.
        """
        named = {
            key: (new, thing)
            for key, new in fresh.items()
            if new.decision.status == "new" and (thing := new.decision.thing)
        }
        hits = parallel_map(lambda of: self._namesakes(*of), named.values())
        asked: dict[str, dict[str, Thing]] = {}
        questions = []
        for (key, (new, _)), ids in zip(named.items(), hits, strict=True):
            same = self._same_name(new.decision, ids)
            _doubt(new.decision, [t for t in same if t.id in new.refused])
            offered = {t.token: t for t in same if t.id not in new.refused}
            if not offered:
                continue
            asked[key] = offered
            wordings = new.decision.wordings
            prompt = self._pick_prompt(new.lane.scope, wordings, offered.values())
            questions.append(Question(key, prompt, _sorted_out(len(wordings), offered)))
        for answer in self.llm.ask_all(self.picking, questions):
            decision, offered = fresh[answer.id].decision, asked[answer.id]
            if isinstance(answer, Failure):
                decision.status, decision.thing = "open", None
                decision.notes.append(f"The model gave no answer: {answer.error}")
                continue
            # An answer that splits the wordings again is no certain match.
            group, *others = answer.output.groups
            if others or group.candidate is None or group.confidence != "high":
                _doubt(decision, offered.values())
                continue
            decision.status, decision.thing = "found", offered[group.candidate]
            decision.confidence = group.confidence
            decision.reason = group.reason
            decision.type_guess = decision.type_confidence = None

    def _namesakes(self, new: _Fresh, thing: Thing) -> list[int]:
        """Search cadre by the name that something new was given."""
        without = self._other(new.decision.wordings[0])
        return self.world.search(
            self.resource, [thing.label], thing.territory, without=without
        )

    def _same_name(self, decision: Decision, ids: Iterable[int]) -> list[Thing]:
        assert decision.thing is not None
        name = clean(decision.thing.label)
        return [
            thing
            for thing in self.world.load(self.resource, ids)
            if name in {clean(n) for n in [thing.label, *thing.names]}
        ]

    def _adopt(self, lane: _Lane, decision: Decision) -> None:
        """Take something new as the source has it."""
        territory = lane.scope.territory
        if territory is None:
            decision.status = "open"
            decision.notes.append("No certain territory")
            return
        label = decision.wordings[0].text
        decision.thing = Thing(label, territory, body=lane.scope.body)
        self._add(lane, decision)

    def _add(self, lane: _Lane, decision: Decision) -> None:
        """Offer something new to the rest of its scope."""
        thing = decision.thing
        if thing is None:
            return
        thing.token = f"new-{len(lane.added) + 1}"
        thing.names = [n.value for n in decision.names if n.value != thing.label]
        thing.records = [
            RecordRef(namespace=self.source.namespace, key=w.key)
            for w in decision.wordings
            if w.identified
        ]
        lane.added[thing.token] = decision

    def _instructions(self, *names: str) -> str:
        text = instructions(*names)
        if self.source.guidance:
            text += f"\n## About this source\n\n{self.source.guidance.strip()}\n"
        return text

    def _pick_prompt(
        self, scope: Scope, chunk: Sequence[Wording], offered: Iterable[Thing]
    ) -> str:
        lines = [self.world.heading(scope), "", "# Mentions", ""]
        for n, wording in enumerate(chunk, 1):
            lines += [f"{n}. {wording.text}", *_evidence(wording)]
        lines += ["", "# Candidates in the database", ""]
        candidates = [f"* {t.token}: {self.world.describe(t)}" for t in offered]
        return "\n".join(lines + (candidates or ["none"]))

    def _rivals_prompt(self, rivals: Sequence[Decision]) -> str:
        thing = rivals[0].thing
        assert thing is not None
        lines = [f"# The {self.noun} in the database", "", self.world.describe(thing)]
        lines += ["", "# Entries", ""]
        for n, decision in enumerate(rivals, 1):
            for wording in decision.wordings:
                lines += [f"{n}. {wording.text}", *_evidence(wording)]
        return "\n".join(lines)

    def _mint_prompt(self, scope: Scope, decision: Decision) -> str:
        lines = [self.world.heading(scope), "", f"# The {self.noun}", ""]
        for wording in decision.wordings:
            lines += [f"* {wording.text}", *_evidence(wording)]
        if decision.likely:
            lines += ["", "# Similar, but not certainly the same", ""]
            lines += [f"* {self.world.describe(t)}" for t in decision.likely]
        return "\n".join(lines)


def _doubt(decision: Decision, things: Iterable[Thing]) -> None:
    """Name things in cadre that something new may be a double of."""
    if things := [t for t in things if t not in decision.likely]:
        decision.likely += things
        decision.notes.append("May be a double")


def _evidence(wording: Wording) -> list[str]:
    lines = [f"Also named: {'; '.join(wording.aliases)}"] if wording.aliases else []
    lines += wording.details
    lines += [f"Quote: {' '.join(q.split())}" for q in wording.quotes]
    return [f"   {line}" for line in lines]


def _lang(code: str | None) -> str | None:
    return iso_639_alpha3(code) if code else None


def _sorted_out(size: int, offered: dict[str, Thing]) -> Check[Groups]:
    """Accept an answer that uses each mention once and only candidates on offer."""
    tokens = frozenset(offered)

    def check(output: Groups) -> str | None:
        used = Counter(n for g in output.groups for n in g.mentions)
        wanted = set(range(1, size + 1))
        if unknown := sorted(used.keys() - wanted):
            return f"These numbers are not in the list: {unknown}"
        if missing := sorted(wanted - used.keys()):
            return f"These numbers are in no group: {missing}"
        if twice := sorted(n for n, count in used.items() if count > 1):
            return f"These numbers are used more than once: {twice}"
        picks = Counter(g.candidate for g in output.groups if g.candidate is not None)
        named = picks.keys() | {token for g in output.groups for token in g.likely}
        if unknown_tokens := sorted(named - tokens):
            return f"These are not candidates: {unknown_tokens}"
        if shared := sorted(token for token, count in picks.items() if count > 1):
            return f"These candidates are given to several groups: {shared}"
        for group in output.groups:
            if strange := {n.mention for n in group.names} - set(group.mentions):
                return f"`names` uses numbers of another group: {sorted(strange)}"
        return None

    return check


def _listed(size: int) -> Check[Whole]:
    def check(output: Whole) -> str | None:
        if output.entry is None or 1 <= output.entry <= size:
            return None
        return f"{output.entry} is not the number of an entry; pick one or null."

    return check


def _typed(codes: Collection[str]) -> Check[Minted]:
    def check(output: Minted) -> str | None:
        if output.type is None or output.type in codes:
            return None
        return f"{output.type!r} is not one of the types; pick one or null."

    return check
