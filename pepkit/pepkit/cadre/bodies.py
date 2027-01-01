"""Bring bodies from Wikidata into cadre, without deciding what type they are."""

from collections.abc import Mapping
from typing import Any

from cadet import CadreClient, RecordRef

from pepkit.cadre.facts import ORIGIN, Facts, write_record
from pepkit.cadre.publish import BODY_FACTS, body_facts
from pepkit.cadre.records import aliases, wd_ref
from pepkit.resolve import Decision, Plan, note
from pepkit.wikidata import Item

# Wikidata has names in dozens of languages, and most repeat each other.
MAX_NAMES = 10


def described(facts: Facts, label: str) -> dict[str, Any]:
    """Pass on what helps to recognise a thing: its other names and its description."""
    names = [f["value"] for prop in ("name", "alias") for f in facts.get(prop, [])]
    notes = [f"Description: {f['value']}" for f in facts.get("description", [])]
    others = [name for name in dict.fromkeys(names) if name != label]
    return {"aliases": others[:MAX_NAMES], "details": notes}


def action(decision: Decision) -> str:
    """Say in a report what a decision does to cadre."""
    if decision.status == "found":
        return "link" if decision.remembered else "match"
    return "create" if decision.status == "new" else f"skip: {decision.status}"


def write_bodies(
    client: CadreClient,
    author: int,
    plan: Plan,
    items: Mapping[str, Item],
    receives: Mapping[str, RecordRef] | None = None,
) -> None:
    """Create the bodies cadre lacks, untyped, and add the QID to those it matched.

    `receives` has the territories that new diplomatic missions are accredited to.
    """
    for decision in plan.bodies:
        if decision.remembered or decision.thing is None:
            continue
        item = items[decision.wordings[0].key]
        data: dict[str, Any] = {
            "facts": body_facts(item, ORIGIN),
            "same_as": aliases(item),
        }
        if decision.status == "found":
            data["same_as"].append(decision.thing.ref)
            data["audit"] = {"note": note(decision)}
        else:
            key = str(decision.thing.territory.id)
            data["label"] = decision.thing.label
            data["territory"] = RecordRef(namespace="ep", key=key)
            if receiving := (receives or {}).get(item.qid):
                data["receiving_territory"] = receiving
        response, _ = write_record(
            client, author, "bodies", wd_ref(item.qid), data, BODY_FACTS
        )
        decision.thing.id = response.json()["id"]


def refresh_body(client: CadreClient, author: int, item: Item) -> int:
    """Update what Wikidata says of a body cadre has, leaving all that was decided on it."""
    data = {"facts": body_facts(item, ORIGIN), "same_as": aliases(item)}
    response, _ = write_record(
        client, author, "bodies", wd_ref(item.qid), data, BODY_FACTS
    )
    return int(response.json()["id"])
