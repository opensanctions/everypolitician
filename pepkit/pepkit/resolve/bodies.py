"""Settle which bodies a source's names mean."""

from collections.abc import Mapping

from cadet import BodyType

from pepkit.resolve.evidence import Decision, Scope, Thing, Wording
from pepkit.resolve.step import Minted, Step


class MintedBody(Minted):
    # Whether it is a body at all, rather than something without a life of its own.
    is_body: bool
    # Of several countries, so that no single territory fits.
    international: bool


class Bodies(Step[MintedBody]):
    resource = "bodies"
    noun = "body"
    minted = MintedBody
    mint_prompts = ("bodies_mint", "bodies_types")

    def search(self, wording: Wording) -> list[int]:
        territory = wording.scope.territory
        hits = self.world.search(
            self.resource, wording.names, territory, without=self._other(wording)
        )
        # Sources call a parliament by names that cadre may not have, in any language.
        return hits + (self.world.legislatures(territory) if territory else [])

    @property
    def types(self) -> Mapping[str, BodyType]:
        return self.world.body_types

    def settle(self, decision: Decision, scope: Scope, minted: MintedBody) -> None:
        decision.reason = "; ".join(r for r in (decision.reason, minted.reason) if r)
        if not minted.is_body:
            decision.status = "none"
            return
        territory = scope.territory
        if territory is None and minted.international:
            territory = self.world.everywhere
        if territory is None:
            decision.status = "open"
            decision.notes.append("No certain territory")
            return
        sure = minted.type if minted.type_confidence == "high" else None
        decision.thing = Thing(minted.label, territory, sure)
