"""Wire shapes of the territory resource."""

from collections.abc import Sequence

from pydantic import Field

from cadre.model import Level, Record, Status, Territory
from cadre.shapes.common import (
    RecordRead,
    RecordRef,
    ResourceWrite,
    SplitWrite,
    WriteModel,
)
from cadre.shapes.fact import FactsRead


class TerritoryFields(WriteModel):
    """What a write sets on a territory, whether it creates, updates or splits."""

    REQUIRED = frozenset({"level"})

    code: str | None = Field(
        default=None,
        examples=["de-bw"],
        description="rigour's code where the territory is one of rigour's; finer "
        "units have none.",
    )
    label: str | None = Field(
        default=None,
        examples=["Baden-Württemberg"],
        description=(
            "Picked from the name, then the alias facts when a write leaves it "
            "empty; a create with neither is refused."
        ),
    )
    level: Level | None = Field(
        default=None,
        description="rigour's levels of government plus `submunicipal`.",
    )
    is_country: bool | None = False
    population: int | None = Field(default=None, ge=0)
    status: Status | None = Field(
        default=Status.active,
        description=(
            "`dissolved` no longer exists but its holders can still matter; "
            "`historical` ceased before the temporal scope of the data and is set by "
            "hand."
        ),
    )
    dissolution_date: str | None = Field(
        default=None,
        examples=["2018-12-31"],
        description=(
            "When a `dissolved` territory ceased to exist, as YYYY, YYYY-MM or "
            "YYYY-MM-DD. No tenure of its positions lasts longer. A write that gives "
            "the territory another status clears it."
        ),
    )
    parent: RecordRef | None = Field(
        default=None,
        description="The territory above; every chain ends in a territory of rigour's.",
    )


class TerritoryWrite(TerritoryFields, ResourceWrite):
    """A territory: one of rigour's, or a finer unit a job adds below them.

    `territory_base` writes rigour's set under the `rigour` namespace.
    """


class TerritorySplit(TerritoryFields, SplitWrite):
    """The records that leave a territory, and what the new one is."""


class TerritoryRead(Territory):
    records: list[RecordRead]

    @classmethod
    def of(cls, territory: Territory, records: Sequence[Record]) -> "TerritoryRead":
        """Build the read shape from a row and its records."""
        return cls(
            **territory.model_dump(),
            records=[RecordRead.model_validate(r) for r in records],
        )


class TerritoryDetail(TerritoryRead):
    """A territory with its live facts, as single reads and writes answer."""

    facts: FactsRead


class TerritoryHit(TerritoryRead):
    """A territory as a reconcile query answers it, with its rank."""

    score: float
