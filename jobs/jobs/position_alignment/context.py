"""What the model sees of a position, snapshotted so a verdict can be replayed."""

from functools import cache, cached_property

from cadet import (
    BodyType,
    CadreClient,
    FactRead,
    Level,
    Position,
    PositionDetail,
    PositionType,
    Rank,
    RecordRef,
    TerritoryDetail,
)
from pydantic import BaseModel

FactsRead = dict[str, list[FactRead]]

NAMES = ("name", "alias")
NOTES = ("description", "notes", "summary")
# Wikidata items bring a description in dozens of languages that mostly say the same.
MAX_NOTES = 3


def live(facts: FactsRead) -> FactsRead:
    return {
        prop: [f for f in values if f.rank != Rank.deprecated]
        for prop, values in facts.items()
    }


def notes(facts: FactsRead) -> list[str]:
    """Pick a few descriptions, the English ones when there are any."""
    found = [f for p in NOTES for f in live(facts).get(p, [])]
    english = [f for f in found if f.lang == "eng"]
    distinct = {f.value.casefold(): f.value for f in reversed(english or found)}
    return list(reversed(distinct.values()))[:MAX_NOTES]


class Name(BaseModel):
    value: str
    lang: str | None = None


class PositionContext(BaseModel):
    """A position as alignment reads it: its names and where it sits."""

    ref: str
    label: str
    names: list[Name]
    notes: list[str]
    territory: list[str]
    territory_notes: list[str] = []
    level: Level
    body: str | None
    body_notes: list[str] = []
    body_type: str | None
    status: str

    def queries(self) -> list[str]:
        """Return the distinct names to reconcile against the position types."""
        return list(dict.fromkeys([self.label, *(n.value for n in self.names)]))


def ref_text(ref: RecordRef) -> str:
    return f"{ref.namespace}:{ref.key}"


def parse_ref(text: str) -> RecordRef:
    namespace, sep, key = text.partition(":")
    if not sep or not namespace or not key:
        raise ValueError(f"Not a record ref, expected namespace:key: {text!r}")
    return RecordRef(namespace=namespace, key=key)


class Lookup:
    """Read the context of positions, memoising the territories and bodies they share."""

    def __init__(self, client: CadreClient) -> None:
        self.client = client
        self.territory = cache(client.get_territory)
        self.body = cache(client.get_body)

    @cached_property
    def body_types(self) -> dict[str, BodyType]:
        return {t.code: t for t in self.client.all_body_types()}

    @cached_property
    def position_types(self) -> dict[str, PositionType]:
        return {t.code: t for t in self.client.all_position_types()}

    def chain(self, territory_id: int) -> list[TerritoryDetail]:
        chain = [self.territory(territory_id)]
        while chain[-1].parent_id is not None and not chain[-1].is_country:
            chain.append(self.territory(chain[-1].parent_id))
        return chain

    def context(self, position: Position | PositionDetail) -> PositionContext:
        if not isinstance(position, PositionDetail):
            position = self.client.get_position(position.id)
        facts = live(position.facts)
        names = [
            Name(value=f.value, lang=f.lang) for p in NAMES for f in facts.get(p, [])
        ]
        chain = self.chain(position.territory_id)
        body = self.body(position.body_id) if position.body_id else None
        return PositionContext(
            ref=ref_text(position.records[0]),
            label=position.label,
            names=[n for n in names if n.value != position.label],
            notes=notes(position.facts),
            territory=[t.label for t in chain],
            territory_notes=notes(chain[0].facts),
            level=chain[0].level,
            body=body.label if body else None,
            body_notes=notes(body.facts) if body else [],
            body_type=body.body_type_code if body else None,
            status=position.status.value,
        )
