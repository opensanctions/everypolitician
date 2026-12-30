"""What a source says about bodies and offices, and what became of it."""

from dataclasses import dataclass, field
from typing import Literal

from cadet import RecordRef, Territory

type Status = Literal["found", "new", "none", "open"]
type Confidence = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class Source:
    """Who speaks, and what holds for everything they say."""

    # The namespace of the records that cadre remembers this source's wordings by.
    namespace: str
    # Stored on every fact, as the mechanism that produced it.
    origin: str
    # What only this source knows, such as which organisations count as bodies.
    guidance: str = ""
    # Whether its values replace those in cadre. It never makes two things the same.
    authoritative: bool = False
    # Whether its entries are records with a label of their own, as in Wikidata. What
    # cadre lacks is then taken as it stands, and no model describes or types it.
    descriptive: bool = False


@dataclass(eq=False, kw_only=True)
class Mention:
    """One place where a source names something."""

    # The name of a place, or a territory where the source leaves no doubt.
    territory: str | Territory | None = None
    # Further facts for a model to read, such as "Shareholders: Deutsche Bahn AG".
    details: list[str] = field(default_factory=list)
    quotes: list[str] = field(default_factory=list)
    url: str | None = None
    # Whom or what the source is talking about. A place name means one place there.
    subject: str = ""
    # The source's own identifier, if it has one. Two of them are never one thing.
    id: str | None = None
    # Other names it has in the source.
    aliases: list[str] = field(default_factory=list)


@dataclass(eq=False)
class BodyMention(Mention):
    text: str


@dataclass(eq=False)
class OfficeMention(Mention):
    text: str
    body: BodyMention | None = None


@dataclass(eq=False)
class Thing:
    """A body or position: one that cadre holds, or one this batch would create."""

    label: str
    territory: Territory
    type_code: str | None = None
    body: "Thing | None" = None
    # Missing until it is in cadre.
    id: int | None = None
    # The records it has in cadre, or that it would be created with.
    records: list[RecordRef] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    # Other live facts and columns, as lines for a model to read.
    details: list[str] = field(default_factory=list)
    # How a prompt refers to it.
    token: str = ""

    @property
    def ref(self) -> RecordRef:
        """Refer to it by the record that every resource in cadre has."""
        if self.id is None:
            raise ValueError(f"{self.label!r} is not in cadre yet")
        return RecordRef(namespace="ep", key=str(self.id))


@dataclass(eq=False)
class Scope:
    """What is settled about some wordings before they are looked at."""

    territory: Territory | None
    body: Thing | None = None
    # An institution the source names that is no body, or not certainly one.
    within: str | None = None

    @property
    def key(self) -> tuple[int | None, int | None, str | None]:
        # Things live as long as the batch, so their identity will do.
        return (
            self.territory.id if self.territory else None,
            id(self.body) if self.body else None,
            self.within,
        )


@dataclass(eq=False)
class Wording:
    """Everything a source says under one name within one scope."""

    key: str
    text: str
    scope: Scope
    mentions: list[Mention] = field(default_factory=list)
    # What helps to tell what it is, gathered over the mentions.
    details: list[str] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)
    # Whether the key is the source's own identifier.
    identified: bool = False

    @property
    def names(self) -> list[str]:
        return [self.text, *self.aliases]

    @property
    def url(self) -> str | None:
        return next((m.url for m in self.mentions if m.url), None)

    @property
    def quotes(self) -> list[str]:
        """Return a quote from each of two mentions."""
        return [m.quotes[0] for m in self.mentions if m.quotes][:2]


@dataclass(frozen=True)
class Name:
    """A wording that names a thing by itself, so that cadre can store it as a name."""

    value: str
    lang: str | None
    url: str | None


@dataclass(eq=False)
class Decision:
    """What some wordings turned out to be.

    `found` is in cadre and `new` would be created. `none` is not a body, and `open`
    can't be written until its territory is known.
    """

    status: Status
    wordings: list[Wording]
    thing: Thing | None = None
    confidence: Confidence | None = None
    reason: str = ""
    names: list[Name] = field(default_factory=list)
    # Things in cadre that may be the same, but not certainly.
    likely: list[Thing] = field(default_factory=list)
    # The type of a new thing as a model sees it, also where it is left out.
    type_guess: str | None = None
    type_confidence: Confidence | None = None
    # cadre already knew the wordings by their keys.
    remembered: bool = False
    notes: list[str] = field(default_factory=list)
    # Names the models and prompts behind it, for the audit log.
    by: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return self.thing.label if self.thing else self.wordings[0].text

    @property
    def size(self) -> int:
        return sum(len(w.mentions) for w in self.wordings)
