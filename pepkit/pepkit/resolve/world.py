"""Read cadre the way the steps need it, once per thing."""

from collections.abc import Iterable, Mapping, Sequence
from functools import cached_property
from itertools import islice
from pathlib import Path
from threading import Lock

from cadet import (
    BodyDetail,
    BodyType,
    CadreClient,
    FactRead,
    NotFound,
    PositionDetail,
    PositionType,
    Rank,
    RecordRef,
    Status,
    Territory,
    TerritoryScope,
)

from pepkit.parallel import parallel_map
from pepkit.resolve.evidence import Scope, Thing

# cadre's code for what no territory holds.
GLOBAL = "zz"
LEGISLATURE = "legislature"
HITS = 8
# Hits to read where some may be left out.
READ = 50
NAMES = ("name", "alias")
# Facts that say what a thing is. Others, such as a phone number, only cost tokens.
TELLING = (
    "description",
    "notes",
    "summary",
    "classification",
    "legalForm",
    "website",
    "incorporationDate",
    "dissolutionDate",
    "inceptionDate",
)
MAX_NAMES = 8
MAX_VALUES = 2
OFFICES = 5


class World:
    """What cadre holds, as things a model can compare.

    It is read once and kept for the batch: what the batch adds is not in it.
    """

    def __init__(self, client: CadreClient) -> None:
        self.client = client
        self._territories: dict[int, Territory] = {}
        self._things: dict[tuple[str, int], Thing] = {}
        self._legislatures: dict[int, list[int]] = {}
        self._lock = Lock()

    @cached_property
    def everywhere(self) -> Territory:
        return self.client.get_territory(GLOBAL)

    @cached_property
    def body_types(self) -> dict[str, BodyType]:
        return {t.code: t for t in self.client.all_body_types()}

    @cached_property
    def position_types(self) -> dict[str, PositionType]:
        return {t.code: t for t in self.client.all_position_types()}

    def territory(self, id: int) -> Territory:
        if id not in self._territories:
            self._territories[id] = self.client.get_territory(id)
        return self._territories[id]

    def chain(self, territory: Territory) -> str:
        """Write a territory with its level and everything above it."""
        parts = []
        above: Territory | None = territory
        while above is not None:
            parts.append(f"{above.label} ({above.level.value})")
            above = self.territory(above.parent_id) if above.parent_id else None
        return " < ".join(parts)

    def held(self, resource: str, ref: RecordRef) -> Thing | None:
        """Return the thing in cadre that has a record, if there is one."""
        get = self.client.get_body if resource == "bodies" else self.client.get_position
        try:
            return self._keep(resource, get(ref))
        except NotFound:
            return None

    def load(self, resource: str, ids: Iterable[int]) -> list[Thing]:
        """Read things with their facts, in the order given."""
        ids = list(dict.fromkeys(ids))
        missing = [id for id in ids if (resource, id) not in self._things]
        get = self.client.get_body if resource == "bodies" else self.client.get_position

        def read(id: int) -> None:
            self._keep(resource, get(id))

        for _ in parallel_map(read, missing):
            pass
        return [self._things[resource, id] for id in ids]

    def _keep(self, resource: str, detail: BodyDetail | PositionDetail) -> Thing:
        key = resource, detail.id
        if key not in self._things:
            thing = (
                self._body(detail)
                if isinstance(detail, BodyDetail)
                else self._position(detail)
            )
            with self._lock:
                self._things.setdefault(key, thing)
        return self._things[key]

    def _body(self, body: BodyDetail) -> Thing:
        details = _telling(body.facts, body.status)
        if body.parent_id:
            details.append(f"part of: {self.client.get_body(body.parent_id).label}")
        details += self._accredited(body.receiving_territory_id)
        offices = islice(self.client.all_positions(body=body.id), OFFICES)
        if labels := "; ".join(p.label for p in offices):
            details.append(f"positions: {labels}")
        return Thing(
            body.label,
            self.territory(body.territory_id),
            body.body_type_code,
            id=body.id,
            records=_refs(body),
            names=_names(body.facts, body.label),
            details=details,
            token=str(body.id),
        )

    def _accredited(self, id: int | None) -> list[str]:
        return [f"accredited to: {self.territory(id).label}"] if id else []

    def _position(self, position: PositionDetail) -> Thing:
        body = self.load("bodies", [position.body_id])[0] if position.body_id else None
        return Thing(
            position.label,
            self.territory(position.territory_id),
            position.position_type_code,
            body,
            id=position.id,
            records=_refs(position),
            names=_names(position.facts, position.label),
            details=[
                *_telling(position.facts, position.status),
                *self._accredited(position.receiving_territory_id),
            ],
            token=str(position.id),
        )

    def search(
        self,
        resource: str,
        names: Sequence[str],
        territory: Territory | None,
        adjacent: Sequence[str] = (),
        without: str | None = None,
    ) -> list[int]:
        """Search a territory and those above and below it, or everywhere without one.

        An international body can be filed under the country it sits in. Things with a
        record in the namespace `without` are left out.
        """
        within = [territory.id] if territory and territory.code != GLOBAL else None
        find = (
            self.client.reconcile_bodies
            if resource == "bodies"
            else self.client.reconcile_positions
        )
        page = find(
            list(names),
            territory=within,
            territory_scope=TerritoryScope.chain,
            adjacent=list(adjacent) or None,
            limit=READ if without else HITS,
        )
        hits = [
            hit.id
            for hit in page.results
            if without not in {r.namespace for r in hit.records}
        ]
        return hits[:HITS]

    def legislatures(self, territory: Territory) -> list[int]:
        """Return the ids of a territory's own legislatures, whatever their names."""
        if territory.id not in self._legislatures:
            found = self.client.all_bodies(territory.id, body_type=LEGISLATURE)
            self._legislatures[territory.id] = [body.id for body in found]
        return self._legislatures[territory.id]

    def list_types(self, resource: str) -> str:
        """Write every type of a resource, as the end of a prompt."""
        types: Mapping[str, BodyType | PositionType] = (
            self.body_types if resource == "bodies" else self.position_types
        )
        lines = "\n".join(_type_line(types[code]) for code in sorted(types))
        return f"\n## Types\n\n{lines}\n"

    def heading(self, scope: Scope) -> str:
        """Write what holds for everything a question is about."""
        place = scope.territory
        lines = [f"Territory: {self.chain(place) if place else 'not known'}"]
        if scope.body:
            lines.append(f"Body: {self.describe(scope.body)}")
        elif scope.within:
            lines.append(f"Institution, not in the database: {scope.within}")
        return "\n".join(lines)

    def describe(self, thing: Thing) -> str:
        """Write a thing on one line, with everything that tells what it is."""
        parts = [thing.label]
        if thing.names:
            parts.append(f"also: {'; '.join(thing.names[:MAX_NAMES])}")
        parts.append(f"type: {thing.type_code or 'none'}")
        parts.append(f"territory: {self.chain(thing.territory)}")
        if thing.body:
            parts.append(f"body: {thing.body.label}")
        return " | ".join([*parts, *thing.details])


def _refs(detail: BodyDetail | PositionDetail) -> list[RecordRef]:
    return [RecordRef(namespace=r.namespace, key=r.key) for r in detail.records]


def instructions(*names: str) -> str:
    """Put a prompt together from the files next to this one."""
    folder = Path(__file__).parent
    return "\n".join(
        (folder / f"{name}.md").read_text(encoding="utf-8") for name in names
    )


def _type_line(kind: BodyType | PositionType) -> str:
    text = f"* {kind.code}: {kind.label}. {kind.description or ''}".rstrip()
    return f"{text} Examples: {'; '.join(kind.examples)}" if kind.examples else text


def _live(facts: Mapping[str, list[FactRead]], prop: str) -> list[str]:
    values = [f.value for f in facts.get(prop, []) if f.rank != Rank.deprecated]
    return list(dict.fromkeys(values))


def _names(facts: Mapping[str, list[FactRead]], label: str) -> list[str]:
    values = [v for prop in NAMES for v in _live(facts, prop) if v != label]
    return list(dict.fromkeys(values))


def _telling(facts: Mapping[str, list[FactRead]], status: Status) -> list[str]:
    lines = [] if status == Status.active else [f"status: {status.value}"]
    for prop in TELLING:
        if values := _live(facts, prop)[:MAX_VALUES]:
            lines.append(f"{prop}: {'; '.join(values)}")
    return lines
