"""What a batch would change in cadre, and the step that changes it."""

from dataclasses import dataclass, field
from typing import Any

from cadet import CadreClient, CadreError, NotFound, RecordRef
from pydantic import JsonValue

from pepkit.keys import clean
from pepkit.parallel import parallel_map
from pepkit.resolve.evidence import (
    Decision,
    Mention,
    Source,
)

# An audit note is read by people. The reports hold the rest.
NOTE_LENGTH = 2000


@dataclass(eq=False)
class Plan:
    """The decisions about a batch. Nothing is in cadre before `write`."""

    source: Source
    bodies: list[Decision] = field(default_factory=list)
    positions: list[Decision] = field(default_factory=list)
    _of: dict[int, Decision] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for decision in [*self.bodies, *self.positions]:
            for wording in decision.wordings:
                for mention in wording.mentions:
                    self._of[id(mention)] = decision

    def of(self, mention: Mention) -> Decision:
        """Return what became of a mention, for placing what a job hangs on it."""
        return self._of[id(mention)]

    def write(self, client: CadreClient) -> None:
        """Write the bodies, then the positions that sit in them.

        A decision that cadre refuses gets a note, and its positions are left out.
        """
        for resource, decisions in (
            ("bodies", self.bodies),
            ("positions", self.positions),
        ):

            def send(decision: Decision, resource: str = resource) -> None:
                self._send(client, resource, decision)

            for _ in parallel_map(send, decisions):
                pass

    def _send(self, client: CadreClient, resource: str, decision: Decision) -> None:
        thing = decision.thing
        if thing is None or decision.status not in ("found", "new"):
            return
        if thing.body is not None and thing.body.id is None:
            decision.notes.append("Not written: its body isn't in cadre")
            return
        ref, *others = [
            RecordRef(namespace=self.source.namespace, key=w.key)
            for w in decision.wordings
        ]
        data = self._data(resource, decision)
        if decision.status == "found" and decision.remembered and not data:
            return
        try:
            for own in [ref, *others]:
                holder = _holder(client, resource, own)
                if holder is not None and holder != thing.id:
                    # Writing would merge the two.
                    decision.notes.append(
                        f"Not written: {own.namespace}/{own.key} is on {holder}"
                    )
                    return
            same = [*([thing.ref] if thing.id is not None else []), *others]
            data |= {"same_as": same, "facts": self._names(decision)}
            data["audit"] = {"note": note(decision)}
            thing.id = int(client.write(resource, ref, data).json()["id"])
        except CadreError as exc:
            decision.notes.append(f"Not written: {exc}")

    def _data(self, resource: str, decision: Decision) -> dict[str, Any]:
        """Return the columns to write: all of something new, else what may change."""
        thing = decision.thing
        assert thing is not None
        type_field = "body_type_code" if resource == "bodies" else "position_type_code"
        data: dict[str, Any] = {}
        if decision.status == "new":
            data = {
                "label": thing.label,
                "territory": RecordRef(namespace="ep", key=str(thing.territory.id)),
            }
            if thing.type_code:
                data[type_field] = thing.type_code
            if thing.body:
                data["body"] = thing.body.ref
            return data
        wording = decision.wordings[0]
        scope = wording.scope
        if resource == "positions" and scope.body and scope.body is not thing.body:
            if thing.body is None or self.source.authoritative:
                data["body"] = scope.body.ref
            else:
                decision.notes.append(f"In cadre it is in {thing.body.label}")
        if self.source.authoritative:
            if thing.label != wording.text:
                data["label"] = wording.text
            if scope.territory and scope.territory.id != thing.territory.id:
                key = str(scope.territory.id)
                data["territory"] = RecordRef(namespace="ep", key=key)
        return data

    def _names(self, decision: Decision) -> dict[str, list[dict[str, JsonValue]]]:
        """Give cadre the names it lacks, so that the next search finds them."""
        thing = decision.thing
        assert thing is not None
        new = decision.status == "new"
        known = set() if new else {clean(n) for n in [thing.label, *thing.names]}
        facts: dict[str, list[dict[str, JsonValue]]] = {}
        for name in decision.names:
            if clean(name.value) in known:
                continue
            known.add(clean(name.value))
            prop = "name" if clean(name.value) == clean(thing.label) else "alias"
            facts.setdefault(prop, []).append(
                {
                    "value": name.value,
                    "lang": name.lang,
                    "source_url": name.url,
                    "origin": self.source.origin,
                    "rank": "web" if name.url else "unsourced",
                }
            )
        return facts


def note(decision: Decision) -> str:
    """Say on what grounds a decision was made, for the audit log."""
    lines = [*decision.by, f"{decision.status}, {decision.confidence} confidence"]
    lines += [decision.reason] if decision.reason else []
    lines += [
        f"May be the same as {thing.id}: {thing.label}"
        for thing in decision.likely
        if thing.id is not None
    ]
    for wording in decision.wordings:
        lines.append(
            f"Source: {wording.text}" + (f" ({u})" if (u := wording.url) else "")
        )
        lines += [f"Quote: {quote}" for quote in wording.quotes]
    return "\n".join(lines)[:NOTE_LENGTH]


def _holder(client: CadreClient, resource: str, ref: RecordRef) -> int | None:
    get = client.get_body if resource == "bodies" else client.get_position
    try:
        return get(ref).id
    except NotFound:
        return None
