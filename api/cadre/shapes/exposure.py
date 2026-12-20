"""Wire shapes of exposure: what the regimes say about a position, a tenure or a person.

Each shape nests the one below it, so a person's answer carries the evidence: the
tenures, their windows under each rule, and the positions those rules came from.
"""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field

from cadre.model import Status, TenureStatus


class WindowState(StrEnum):
    """What one rule says about a tenure on a given day."""

    # The regime requires PEP treatment: in office, or within `after_office_minimum`.
    exposed = "exposed"
    # The regime only permits continued treatment, within `after_office_maximum`.
    former = "former"
    lapsed = "lapsed"


class Discard(StrEnum):
    """The system rule that removes a person, whatever their tenures."""

    # Dead for longer than the data of the dead is held.
    dead = "dead"
    # Born so long ago, with no death date, that they are presumed dead.
    aged = "aged"
    minor = "minor"


class Pending(StrEnum):
    """Why a person's data is held only until a known day."""

    dead = "dead"
    # No tenure of theirs is in a position that a rule covers or that awaits review.
    out_of_scope = "out_of_scope"


class PositionExposure(BaseModel):
    """The rules, regimes and topics of a position: the policy side of exposure."""

    position: int
    status: Status = Field(
        description="A historical position has no rules and no regimes."
    )
    rules: list[str] = Field(description="Codes of the rules that cover the position.")
    regimes: list[str] = Field(description="Codes of the regimes of those rules.")
    topics: list[str] = Field(
        description=(
            "FollowTheMoney topics of the position type, the body type and the "
            "territory's level."
        )
    )
    in_scope: bool = Field(
        description=(
            "Whether holding the position keeps a person's data: a rule covers "
            "it, or it has no type yet. Never for a historical position."
        )
    )


class RuleWindow(BaseModel):
    """What one rule says about a tenure on the day asked about."""

    rule: str
    regime: str
    state: WindowState
    exposed_until: date | None = Field(
        description="Last day the regime requires treatment; null means no end."
    )
    former_until: date | None = Field(
        description="Last day the regime permits treatment; null means no end."
    )


class TenureExposure(BaseModel):
    """A tenure's windows under every rule of its position."""

    tenure: int
    as_of: date
    position: PositionExposure
    status: TenureStatus
    ended_on: str | None
    windows: list[RuleWindow] = Field(
        description=(
            "One per rule of the position; none when the position is historical or "
            "the tenure starts after `as_of`."
        )
    )


class RegimeExposure(BaseModel):
    """What one regime says about a person, folded over their tenures."""

    regime: str
    state: WindowState = Field(description="Exposed or former, never lapsed.")
    until: date | None = Field(
        description="Last day any window under the regime holds; null means no end."
    )


class PersonExposure(BaseModel):
    """The regimes that apply to a person, and whether and how long their data is held."""

    person: int
    as_of: date
    discarded: Discard | None = Field(
        description="The system rule that removes the person, if one does."
    )
    regimes: list[RegimeExposure] = Field(
        description=(
            "Narrowed by the `regime` filter; empty when discarded. The exporter "
            "keeps a person while there is one."
        )
    )
    in_scope: bool = Field(
        description="Whether any tenure is in a position that keeps their data."
    )
    pending: Pending | None = Field(
        description="Why the data is due to be deleted; null when it is not."
    )
    remove_on: date | None = Field(
        description="First day the data may be deleted, even once it has passed."
    )
    tenures: list[TenureExposure]
