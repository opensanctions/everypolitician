"""Wikidata organisation evidence, independent of publication policy."""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, timedelta

from rigour.ids.wikidata import is_qid

from pepkit.wikidata.client import WikidataClient
from pepkit.wikidata.model import Item
from pepkit.wikidata.sparql import SparqlClient

RELATIONS = ("P127", "P749", "P361")


def types(item: Item, today: date, classes: dict[str, set[str]]) -> set[str]:
    """Return an organisation's current classes and legal forms, and what they fall under."""
    return {
        t
        for prop in ("P31", "P1454")
        for c in item.claims(prop)
        if c.current(today)
        and (q := c.qid)
        and all(end.snaktype == "novalue" or end.time for end in c.qualifiers("P582"))
        for t in classes.get(q, set()) | {q}
    }


def related(
    wd: WikidataClient,
    items: Iterable[Item],
    today: date,
    properties: tuple[str, ...] = RELATIONS,
    *,
    depth: int = 1,
    exclude: Iterable[str] = (),
) -> dict[str, Item]:
    frontier = list(items)
    visited = set(exclude) | {i.qid for i in frontier}
    seen: dict[str, Item] = {}
    for _ in range(depth):
        keys = {
            q for i in frontier for p in properties for q in i.current_qids(p, today)
        } - visited
        if not keys:
            break
        visited.update(keys)
        fetched = wd.fetch_items(sorted(keys))
        seen.update(fetched)
        frontier = list(fetched.values())
    return seen


def values_for(qids: set[str]) -> str:
    if not qids or not all(map(is_qid, qids)):
        raise ValueError("Expected Wikidata QIDs")
    return " ".join("wd:" + q for q in sorted(qids))


def subclasses(
    roots: set[str], service: SparqlClient, age: timedelta
) -> dict[str, set[str]]:
    """One reusable subclass closure, including municipal and historic forms."""
    values = values_for(roots)
    query = f"""SELECT DISTINCT ?class ?root WHERE {{
        VALUES ?root {{ {values} }} ?class wdt:P279* ?root .
    }}"""
    result = {q: {q} for q in roots}
    for row in service.select(query, age):
        # Some properties are filed as subclasses too.
        if row["class"].item_id:
            result.setdefault(row["class"].qid, set()).add(row["root"].qid)
    return result


def typed(
    roots: set[str], service: SparqlClient, age: timedelta
) -> dict[str, set[str]]:
    """Start at the narrow end of each property and reuse the index across countries.

    WDQS can time out if it starts by enumerating every item in Germany.
    """
    result: dict[str, set[str]] = defaultdict(set)
    for prop in ("P31", "P1454"):
        query = f"""SELECT DISTINCT ?item ?country WHERE {{
      hint:Query hint:optimizer "None" .
      VALUES ?base {{ {values_for(roots)} }}
      ?class wdt:P279* ?base .
      ?statement ps:{prop} ?class .
      ?item p:{prop} ?statement ; wdt:P17 ?country .
    }}"""
        for row in service.select(query, age):
            if row["country"].item_id:
                result[row["country"].qid].add(row["item"].qid)
    return dict(result)
