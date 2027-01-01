"""Settle which positions a source's titles mean."""

from collections.abc import Mapping

from cadet import PositionType

from pepkit.naming import Basis
from pepkit.resolve.evidence import Decision, Scope, Thing, Wording
from pepkit.resolve.step import Minted, Step


class MintedPosition(Minted):
    basis: Basis


class Positions(Step[MintedPosition]):
    resource = "positions"
    noun = "position"
    minted = MintedPosition
    mint_prompts = ("positions_mint", "../naming_rules", "positions_types")

    def search(self, wording: Wording) -> list[int]:
        body = wording.scope.body
        names = wording.names
        if body:
            # Titles such as "Chairman" are only found by what they are chairing.
            names.append(f"{wording.text} {body.label}")
        elif wording.scope.within:
            names.append(f"{wording.text} {wording.scope.within}")
        adjacent = [f"body:{body.id}"] if body and body.id else []
        return self.world.search(
            self.resource,
            names,
            wording.scope.territory,
            adjacent,
            without=self._other(wording),
        )

    @property
    def types(self) -> Mapping[str, PositionType]:
        return self.world.position_types

    def settle(self, decision: Decision, scope: Scope, minted: MintedPosition) -> None:
        decision.reason = "; ".join(r for r in (decision.reason, minted.reason) if r)
        if minted.basis == "knowledge":
            decision.notes.append("The title is not from the source")
        assert scope.territory is not None, "offices without a territory aren't asked"
        sure = minted.type if minted.type_confidence == "high" else None
        decision.thing = Thing(minted.label, scope.territory, sure, scope.body)
