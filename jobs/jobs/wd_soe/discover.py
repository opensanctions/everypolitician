"""Discover enterprises, keeping ownership evidence separate from SOE markers."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from cadet import Territory
from pepkit import orgs
from pepkit.sparql import SparqlClient
from pepkit.wikidata import Item, WikidataClient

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
    return orgs.subclasses(EXCLUDED | {SOE, MUNICIPAL}, service, age)


def typed(service: SparqlClient, age: timedelta) -> dict[str, set[str]]:
    return orgs.typed({SOE, MUNICIPAL}, service, age)


def ownership(
    service: SparqlClient, root: str, areas: set[str], age: timedelta
) -> dict[str, set[str]]:
    return orgs.domestic_paths(GOVERNMENT, LINKS, service, root, areas, age)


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
        return orgs.related(wd, items, self.today, LINKS, depth=3, exclude=self.areas)

    def jurisdiction(
        self, item: Item, owners: dict[str, Item]
    ) -> tuple[str | None, str]:
        types = orgs.Organisation(item).types(self.today, self.types)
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
