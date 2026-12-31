"""Wire shapes of the person resource."""

from collections.abc import Sequence

from pydantic import Field

from cadre.model import Person, Record
from cadre.shapes.common import RecordRead, ResourceWrite, SplitWrite, WriteModel
from cadre.shapes.fact import FactsRead


class PersonFields(WriteModel):
    """What a write sets on a person, whether it creates, updates or splits."""

    label: str | None = Field(
        default=None,
        examples=["Olaf Scholz"],
        description=(
            "Picked from the name, then the alias facts when a write leaves it "
            "empty; a create with neither is refused."
        ),
    )


class PersonWrite(PersonFields, ResourceWrite):
    """A person: a holder of positions; everything beyond the label is facts."""


class PersonSplit(PersonFields, SplitWrite):
    """The records that leave a person, and what the new one is."""


class PersonRead(Person):
    records: list[RecordRead]
    country_ids: list[int] = Field(
        description=(
            "The territories the person is of: those their nationality and "
            "citizenship facts name, and the countries their offices lie in. Empty "
            "for a slimmed person, and for a restricted one shown to a caller "
            "who may not decide about them."
        )
    )

    @classmethod
    def of(
        cls, person: Person, records: Sequence[Record], country_ids: Sequence[int]
    ) -> "PersonRead":
        """Build the read shape from a row, its records and its countries."""
        return cls(
            **person.model_dump(),
            records=[RecordRead.model_validate(r) for r in records],
            country_ids=list(country_ids),
        )


class PersonDetail(PersonRead):
    """A person with its live facts, as single reads and writes answer."""

    facts: FactsRead


class PersonHit(PersonRead):
    """A person as a reconcile query answers it, with its rank."""

    score: float
