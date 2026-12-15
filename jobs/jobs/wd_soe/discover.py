"""Discover enterprises, keeping ownership evidence separate from SOE markers."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from cadet import Territory
from pepkit.sparql import SparqlClient
from pepkit.wikidata import Claim, Item, WikidataClient

from jobs.wikidata.territories import areas_for, country_qids

SOE = "Q270791"
MUNICIPAL = "Q1780371"
# These are subnational even though Wikidata classes them under the national
# marker. A country alone cannot place their offices.
LOCAL = {
    "Q111302220",  # local French EPIC
    "Q2946028",  # regional pedagogical documentation centre
    "Q15750017",
    "Q107378948",  # Belgian intermunicipal organisations
    "Q1507070",
    "Q78068482",
    "Q1802164",  # German state enterprises
    "Q87648631",  # Italian territorial health authority
}
# The public limited company form doesn't establish state ownership. A
# foreign state enterprise can't be assigned by country of registration.
REVIEW_TYPES = {"Q130285198", "Q124347900", "Q129989713"}
EXCLUDED = {"Q2531989", "Q835400", "Q12041652", "Q4380220", "Q213283", "Q849866"}
GOVERNMENT = {"Q192350", "Q7188", "Q327333", "Q35798"}
LINKS = ("P127", "P749")


def classes(service: SparqlClient, age: timedelta) -> dict[str, set[str]]:
    """One reusable subclass closure, including municipal and historic forms."""
    roots = EXCLUDED | {SOE, MUNICIPAL}
    values = " ".join(f"wd:{q}" for q in sorted(roots))
    query = f"""SELECT DISTINCT ?class ?root WHERE {{
        VALUES ?root {{ {values} }} ?class wdt:P279* ?root .
    }}"""
    result = {q: {q} for q in roots}
    for row in service.select(query, age):
        result.setdefault(row["class"].qid, set()).add(row["root"].qid)
    return result


def typed(service: SparqlClient, age: timedelta) -> dict[str, set[str]]:
    """Start at the narrow end of each property and reuse the index across countries.

    WDQS can time out if it starts by enumerating every item in Germany.
    """
    result: dict[str, set[str]] = defaultdict(set)
    for prop in ("P31", "P1454"):
        query = f"""SELECT DISTINCT ?item ?country WHERE {{
      hint:Query hint:optimizer "None" .
      VALUES ?base {{ wd:Q270791 wd:Q1780371 }}
      ?class wdt:P279* ?base .
      ?statement ps:{prop} ?class .
      ?item p:{prop} ?statement ; wdt:P17 ?country .
    }}"""
        for row in service.select(query, age):
            if row["country"].item_id:
                result[row["country"].qid].add(row["item"].qid)
    return dict(result)


def ownership(
    service: SparqlClient, root: str, areas: set[str], age: timedelta
) -> dict[str, set[str]]:
    """Walk domestic ownership edges backwards from public actors in the dump.

    The dump is a review queue. Never use these links to publish a body or
    choose its jurisdiction without checking the source items.
    """
    types = " ".join(f"wd:{q}" for q in sorted(GOVERNMENT))
    query = f"""SELECT DISTINCT ?actor WHERE {{
        VALUES ?kind {{ {types} }}
        ?actor wdt:P31 ?kind ; wdt:P17 wd:{root} .
    }}"""
    actors = areas | {row["actor"].qid for row in service.select(query, age)}
    edges: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for prop in LINKS:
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


@dataclass
class Country:
    root: str
    areas: dict[str, Territory]
    types: dict[str, set[str]]
    today: date

    @classmethod
    def from_territories(
        cls,
        root: str,
        territories: Iterable[Territory],
        types: dict[str, set[str]],
        today: date,
    ) -> "Country":
        return cls(root, areas_for(root, territories), types, today)

    @property
    def country_qids(self) -> set[str]:
        return country_qids(self.root, self.areas)

    def parents(self, item: Item) -> set[str]:
        return {q for p in LINKS for q in item.current_qids(p, self.today)}

    def owners(self, wd: WikidataClient, items: Iterable[Item]) -> dict[str, Item]:
        seen: dict[str, Item] = {}
        frontier = list(items)
        for _ in range(3):
            keys = (
                {q for i in frontier for q in self.parents(i)}
                - self.areas.keys()
                - seen.keys()
            )
            if not keys:
                break
            fetched = wd.fetch_items(sorted(keys))
            seen.update(fetched)
            frontier = list(fetched.values())
        return seen

    def jurisdiction(
        self, item: Item, owners: dict[str, Item]
    ) -> tuple[str | None, str]:
        types = {
            t
            for p in ("P31", "P1454")
            for c in item.claims(p)
            if c.current(self.today)
            and (q := c.qid)
            and all(
                end.get("snaktype") == "novalue" or Claim({"mainsnak": end}).time
                for end in c.data.get("qualifiers", {}).get("P582", [])
            )
            for t in self.types.get(q, set()) | {q}
        }
        if types & REVIEW_TYPES:
            return None, "uncertain legal form or foreign state control"
        if types & EXCLUDED:
            return None, "historical or excluded type"
        if not types & {SOE, MUNICIPAL}:
            return None, "no current SOE marker"
        countries = item.current_qids("P17", self.today)
        if not countries or countries - self.country_qids:
            return None, "missing or conflicting country"
        if any(
            not c.time or c.time < self.today.isoformat()[: len(c.time)]
            for c in item.best("P576")
        ):
            return None, "dissolved or uncertain dissolution"
        choices = item.current_qids("P1001", self.today)
        frontier = self.parents(item)
        seen = {item.qid}
        for _ in range(3):
            above: set[str] = set()
            for q in sorted(frontier - seen):
                seen.add(q)
                if q in self.areas:
                    choices.add(q)
                    continue
                owner = owners.get(q)
                if not owner:
                    return None, f"unresolved owner {q}"
                if owner.qid in self.areas:
                    choices.add(owner.qid)
                    continue
                places = owner.current_qids("P1001", self.today)
                kinds = owner.current_qids("P31", self.today)
                if kinds & GOVERNMENT:
                    places = places or owner.current_qids("P17", self.today)
                    if not places:
                        return None, f"unresolved government {q}"
                # A region may be typed only as a country-specific class
                # (e.g. Austrian federal state). ISO subdivision codes, or a
                # local government and administrative children, are sufficient
                # to rule out falling back to the enterprise country.
                if (
                    kinds & {"Q515", "Q15284", "Q56061", "Q486972", "Q6256"}
                    or any(
                        c.current(self.today) and c.value for c in owner.claims("P300")
                    )
                    or (
                        owner.current_qids("P150", self.today)
                        and (
                            owner.current_qids("P6", self.today)
                            or owner.current_qids("P194", self.today)
                        )
                    )
                ):
                    return None, f"unresolved controlling territory {q}"
                if places:
                    choices.update(places)
                else:
                    above.update(self.parents(owner))
            frontier = above
        if choices - self.areas.keys():
            return None, "unknown or foreign jurisdiction " + " ".join(sorted(choices))
        if len({self.areas[q].id for q in choices}) > 1:
            # For explicitly typed joint national/regional enterprises the
            # national tier is the common jurisdiction. A stake alone never
            # establishes the SOE marker or proves majority control.
            direct = item.current_qids("P127", self.today)
            if (
                self.root in direct
                and choices <= direct
                and not (types & (LOCAL | {MUNICIPAL}))
                and not (item.current_qids("P1001", self.today) - self.country_qids)
                and all(
                    self.areas[q].level.value == "regional"
                    for q in choices - self.country_qids
                )
                and all(
                    q in self.areas
                    or (
                        q in owners
                        and owners[q].current_qids("P17", self.today) == {self.root}
                    )
                    for q in direct
                )
            ):
                return self.root, "joint national and regional ownership " + " ".join(
                    sorted(direct)
                )
            return None, "competing jurisdictions " + " ".join(sorted(choices))
        territory = min(choices, default=self.root)
        if types & LOCAL and self.areas[territory].is_country:
            return None, "unresolved local control"
        if MUNICIPAL in types and self.areas[territory].level.value not in {
            "municipal",
            "submunicipal",
        }:
            return None, "unresolved municipal control"
        return territory, ""
