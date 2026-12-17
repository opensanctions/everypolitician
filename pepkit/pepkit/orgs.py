"""Wikidata organisation evidence, independent of publication policy."""

from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta

from rigour.ids.wikidata import is_qid

from pepkit.sparql import SparqlClient
from pepkit.wikidata import Claim, Item, WikidataClient, languages

RELATIONS = ("P127", "P749", "P361")
PROPERTIES = (
    "P31",
    "P1454",
    "P17",
    "P131",
    "P1001",
    "P571",
    "P576",
    "P2388",
    *RELATIONS,
)


def label(item: Item) -> str:
    return pick_label(item.labels)[1]


def pick_label(values: Iterable[tuple[str, str]]) -> tuple[str, str]:
    """Choose one display label and its cadre language code.

    Use this where a label goes out alongside its language, such as a CSV row
    built from SPARQL `rdfs:label` bindings. Returns empty strings when no
    label is in a language cadre accepts.
    """
    names = dict(languages(values))
    for lang in ("eng", "mul"):
        if names.get(lang):
            return lang, names[lang]
    return min(((v, k) for k, v in names.items()), default=("", ""))[::-1]


@dataclass(frozen=True)
class Organisation:
    item: Item

    def evidence(
        self, properties: Iterable[str] = PROPERTIES
    ) -> Iterator[tuple[str, Claim]]:
        for p in properties:
            for c in self.item.claims(p):
                if c.rank != "deprecated":
                    yield p, c

    def current(self, properties: Iterable[str], today: date) -> set[str]:
        return {q for p in properties for q in self.item.current_qids(p, today)}

    def types(self, today: date, classes: dict[str, set[str]]) -> set[str]:
        return {
            t
            for _, c in self.evidence(("P31", "P1454"))
            if c.current(today)
            and (q := c.qid)
            and all(
                end.get("snaktype") == "novalue" or Claim({"mainsnak": end}).time
                for end in c.data.get("qualifiers", {}).get("P582", [])
            )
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
            q for i in frontier for q in Organisation(i).current(properties, today)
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


def by_country(
    service: SparqlClient, countries: set[str], root: str, age: timedelta
) -> dict[str, set[str]]:
    places = values_for(countries)
    rows = service.select(
        f"""SELECT DISTINCT ?item ?class WHERE {{
        VALUES ?country {{ {places} }}
        ?item wdt:P17 ?country ; wdt:P31 ?class .
        ?class wdt:P279* {values_for({root})} .
    }}""",
        age,
    )
    result: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        result[row["item"].qid].add(row["class"].qid)
    return dict(result)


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


def domestic_paths(
    actors_by_type: set[str],
    properties: tuple[str, ...],
    service: SparqlClient,
    root: str,
    areas: set[str],
    age: timedelta,
) -> dict[str, set[str]]:
    """Walk domestic ownership edges backwards from public actors in the dump.

    The dump is a review queue. Never use these links to publish a body or
    choose its jurisdiction without checking the source items.
    """
    types = values_for(actors_by_type)
    values_for({root})
    if set(properties) - set(RELATIONS):
        raise ValueError("Invalid relation")
    query = f"""SELECT DISTINCT ?actor WHERE {{
        VALUES ?kind {{ {types} }}
        ?actor wdt:P31 ?kind ; wdt:P17 wd:{root} .
    }}"""
    actors = areas | {row["actor"].qid for row in service.select(query, age)}
    edges: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for prop in properties:
        query = f"""SELECT DISTINCT ?item ?owner WHERE {{
            ?item wdt:P17 wd:{root} ; wdt:{prop} ?owner .
        }}"""
        for row in service.select(query, age):
            if owner := row["owner"].item_id:
                edges[owner].append((prop, row["item"].qid))
    paths: dict[str, set[str]] = defaultdict(set)
    frontier: list[tuple[str, tuple[str, ...]]] = [(key, (key,)) for key in actors]
    for _ in range(3):
        following: list[tuple[str, tuple[str, ...]]] = []
        for parent, path in frontier:
            for prop, child in edges[parent]:
                if child in path or child in actors:
                    continue
                chain = (child, prop, *path)
                paths[child].add(" ".join(chain))
                following.append((child, chain))
        frontier = following
    return dict(paths)
