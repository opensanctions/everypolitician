from typing import Any

from pepkit.wikidata import Item


def link(qid: str, guid: str = "", **scope: str) -> dict[str, Any]:
    return {
        "mainsnak": {"datavalue": {"value": {"id": qid}}},
        "id": guid,
        "rank": "normal",
        "qualifiers": {
            prop: [link(target)["mainsnak"]] for prop, target in scope.items()
        },
    }


def item(qid: str, **claims: list[dict[str, Any]]) -> Item:
    return Item(qid, {"id": qid, "labels": {}, "claims": claims})
