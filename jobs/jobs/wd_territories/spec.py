"""Describe the kinds of government that a country recognises."""

import csv
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator
from rigour.territories import get_territory
from yaml.loader import SafeLoader
from yaml.nodes import MappingNode

COUNTRIES = Path(__file__).parent / "countries"
LEVELS = ("regional", "subregional", "municipal", "submunicipal")
QID = Annotated[str, Field(pattern=r"^Q[1-9][0-9]*$")]
Text = Annotated[str, Field(min_length=1)]
Property = Annotated[str, Field(pattern=r"^P[1-9][0-9]*$")]


class Model(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)


class Kind(Model):
    label: Text
    level: Literal["regional", "subregional", "municipal", "submunicipal"]
    parents: list[Text] = Field(min_length=1)
    classes: dict[QID, Text] = Field(default_factory=dict)
    rigour: bool = False
    children_of: Text | None = None
    required_identifier: Property | None = None
    # A tier that nothing is filed below, as French communes stay under their
    # department although their items name the arrondissement.
    leaf: bool = False


class Override(Model):
    kind: Text
    parent: QID | None = None
    status: Literal["historical", "dissolved"] | None = None
    # Takes over what a dissolved unit contained, until the items below name it.
    successor: QID | None = None
    note: Text


class Alias(Model):
    """Name another item for the same place, so that what cites it finds the territory."""

    of: QID
    note: Text


class Population(Model):
    """Give a population Wikidata lacks, as an unknown one meets no threshold."""

    value: int = Field(gt=0)
    observed: Annotated[str, Field(pattern=r"^[0-9]{4}(-[0-9]{2}){0,2}$")]
    source: Text


class Membership(Model):
    """Match a body and its members' enclosing governments by official codes."""

    file: Annotated[str, Field(pattern=r"^[a-z0-9-]+\.csv$")]
    source: Text
    kinds: list[Text] = Field(min_length=1)
    identifier: Property
    parents: dict[Text, Property] = Field(min_length=1)
    aliases: dict[Text, dict[Text, QID]] = Field(default_factory=dict)

    def read(self) -> dict[str, dict[str, set[str]]]:
        rows: dict[str, dict[str, set[str]]] = {}
        with (COUNTRIES / self.file).open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != ["code", *self.parents]:
                raise ValueError(f"Unexpected columns in {self.file}")
            for row in reader:
                if None in row or not all(row.values()):
                    raise ValueError(f"Incomplete row {reader.line_num} in {self.file}")
                group = rows.setdefault(row["code"], {})
                for kind in self.parents:
                    group.setdefault(kind, set()).add(row[kind])
        if not rows:
            raise ValueError(f"Empty membership list {self.file}")
        return rows


class Spec(Model):
    country: str = Field(pattern=r"^[a-z]{2}$")
    wikidata_country: QID | None = None
    # The state that units name as their country (P17) where the root is no state.
    sovereign: QID | None = None
    former_classes: dict[QID, Text] = Field(default_factory=dict)
    kinds: dict[Text, Kind] = Field(min_length=1)
    overrides: dict[QID, Override] = Field(default_factory=dict)
    exclude: dict[QID, Text] = Field(default_factory=dict)
    aliases: dict[QID, Alias] = Field(default_factory=dict)
    populations: dict[QID, Population] = Field(default_factory=dict)
    membership: Membership | None = None

    @property
    def root(self) -> str:
        root = get_territory(self.country)
        if root is None or root.code != self.country or not root.qid:
            raise ValueError(f"Unknown rigour root {self.country}")
        if self.wikidata_country is not None:
            if self.wikidata_country not in root.qids:
                raise ValueError(
                    f"{self.wikidata_country} does not identify {self.country}"
                )
            return self.wikidata_country
        return root.qid

    def order(self) -> list[str]:
        graph = {key: k.parents for key, k in self.kinds.items()}
        return [k for k in TopologicalSorter(graph).static_order() if k != "country"]

    @model_validator(mode="after")
    def check_hierarchy(self) -> Self:
        if (
            "country" in self.kinds
            or self.root in self.exclude
            or self.root in self.overrides
        ):
            raise ValueError("The country root is reserved")
        classes: set[str] = set()
        for key, kind in self.kinds.items():
            if not (
                kind.rigour
                or kind.classes
                or kind.children_of
                or any(o.kind == key for o in self.overrides.values())
            ):
                raise ValueError(f"No discovery rule for {key}")
            if classes.intersection(kind.classes):
                raise ValueError(f"Repeated class in {key}")
            classes.update(kind.classes)
            if kind.children_of and kind.children_of not in kind.parents:
                raise ValueError(f"children_of must name a parent of {key}")
            if len(set(kind.parents)) != len(kind.parents):
                raise ValueError(f"Repeated parent for {key}")
            for name in kind.parents:
                if name == "country":
                    continue
                parent = self.kinds.get(name)
                if parent is None or LEVELS.index(parent.level) > LEVELS.index(
                    kind.level
                ):
                    raise ValueError(f"Invalid parent {name} for {key}")
                if parent.leaf:
                    raise ValueError(f"Nothing can be below {name}, but {key} is")
        for qid, override in self.overrides.items():
            if (
                qid in self.exclude
                or override.kind not in self.kinds
                or override.parent == qid
                or override.parent in self.exclude
                or (override.successor and override.status != "dissolved")
            ):
                raise ValueError(f"Invalid override for {qid}")
        for qid, alias in self.aliases.items():
            if (
                qid in self.overrides
                or qid in self.exclude
                or qid == self.root
                or alias.of in self.aliases
                or alias.of in self.exclude
            ):
                raise ValueError(f"Invalid alias {qid}")
        if roster := self.membership:
            for name in roster.kinds:
                if name not in self.kinds or not set(roster.parents).issubset(
                    self.kinds[name].parents
                ):
                    raise ValueError(f"Invalid membership hierarchy for {name}")
            if roster.aliases.keys() - roster.parents.keys():
                raise ValueError("Unknown membership parent alias")
            roster.read()
        try:
            self.order()
        except CycleError as exc:
            raise ValueError(f"Cycle in parent kinds: {exc}") from exc
        return self


class Loader(SafeLoader):
    def construct_mapping(
        self, node: MappingNode, deep: bool = False
    ) -> dict[Any, Any]:
        mapping = super().construct_mapping(node, deep)
        if len(node.value) != len(mapping):
            raise ValueError(f"Duplicate YAML key in mapping at {node.start_mark}")
        return mapping


def load(country: str) -> Spec:
    """Load a country by rigour code before issuing any network requests."""
    if len(country) != 2 or not country.isascii() or not country.isalpha():
        raise ValueError(f"Invalid country code {country}")
    path = COUNTRIES / f"{country.lower()}.yml"
    with path.open() as stream:
        spec = Spec.model_validate(yaml.load(stream, Loader=Loader))
    if spec.country != path.stem:
        raise ValueError(f"Wrong country in {path}")
    return spec
