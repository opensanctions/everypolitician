"""Decide from its current claims whether a candidate belongs in a country, and where."""

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date

from cadet import Territory
from pepkit.cadre.territories import areas_for, country_qids
from pepkit.keys import clean
from pepkit.wikidata import Item, WikidataClient, label, orgs

from jobs.wd_bodies.discover import (
    BUSINESS,
    GOVERNMENT,
    LEADERS,
    LINKED,
    MARKED,
    MUNICIPAL,
    OWNER,
    PARTY,
    SOE,
    SPORTS,
    reviewed_classes,
)

LINKS = tuple(LINKED.values())
# Some ministries are classed as nothing more than a government agency.
MINISTRY = re.compile(r"(\w+ )?ministry (of|for)\b", re.IGNORECASE)
# Shorter names turn up inside ordinary words.
REGION_NAME, TOWN_NAME = 5, 4


def _plain(name: str) -> str:
    """Drop accents, so that the adjective Steiermärkisch begins with Steiermark."""
    letters = unicodedata.normalize("NFKD", clean(name))
    return "".join(c for c in letters if not unicodedata.combining(c))


@dataclass
class Country:
    """A country's territories, and the classes that say what its bodies are."""

    root: str
    areas: dict[str, Territory]
    # The reviewed classes above each class.
    types: dict[str, set[str]]
    today: date
    # The names of each of its places, as `_plain` writes them, then those of its
    # regions and of the places below them.
    names: dict[str, set[str]] = field(default_factory=dict)
    regions: set[str] = field(default_factory=set)
    towns: set[str] = field(default_factory=set)

    @classmethod
    def from_territories(
        cls,
        root: str,
        territories: Iterable[Territory],
        types: dict[str, set[str]],
        today: date,
        places: Mapping[str, Item] | None = None,
    ) -> "Country":
        """Put a country together. `places` adds the names Wikidata has for its regions."""
        country = cls(root, areas_for(root, territories), types, today)

        def names(qid: str) -> set[str]:
            item = (places or {}).get(qid)
            labels = [name for _, name in item.labels] if item else []
            return {_plain(name) for name in [country.areas[qid].label, *labels]}

        # The State of Mexico and the canton of Luxembourg are named like the country.
        own = names(root)
        for qid, area in country.areas.items():
            regional = area.level.value == "regional"
            country.names[qid] = names(qid) - own
            (country.regions if regional else country.towns).update(country.names[qid])
        return country

    def named_place(
        self, item: Item, towns: bool, among: Iterable[str] | None = None
    ) -> str | None:
        """Return the region, or also the town, that a body has in its name.

        `among` has the QIDs of the only places to look for.
        """
        wanted = (
            self.regions | self.towns
            if among is None
            else {name for q in among for name in self.names.get(q, ())}
        )
        for name in dict.fromkeys(_plain(name) for _, name in item.labels):
            for word in re.finditer(r"\w+", name):
                rest = name[word.start() :]
                for end in range(TOWN_NAME, len(rest) + 1):
                    part = rest[:end]
                    if part not in wanted:
                        continue
                    if end >= REGION_NAME and part in self.regions:
                        return part
                    if (
                        towns
                        and part in self.towns
                        and not rest[end : end + 1].isalnum()
                    ):
                        return part
        return None

    @property
    def country_qids(self) -> set[str]:
        return country_qids(self.root, self.areas)

    def parents(self, item: Item) -> set[str]:
        return {q for p in LINKS for q in item.current_qids(p, self.today)}

    def owners(self, wd: WikidataClient, items: Iterable[Item]) -> dict[str, Item]:
        """Fetch what is above the items, umbrella organisations included."""
        links = (*LINKS, "P361")
        items = list(items)
        above = orgs.related(wd, items, self.today, links, depth=3, exclude=self.areas)
        # One candidate can own another.
        return above | {item.qid: item for item in items}

    def place(
        self, item: Item, found_by: set[str], owners: dict[str, Item]
    ) -> tuple[str | None, str]:
        """Return the QID of a body's territory, or why it can't be taken.

        A wrong territory changes who is screened, so the country only stands in where
        nothing points to a smaller one.
        """
        types = orgs.types(item, self.today, self.types)
        classes = reviewed_classes()
        if types & classes["drop"] or MINISTRY.match(label(item)):
            return None, "excluded type"
        if types & classes["review"]:
            return None, "uncertain legal form or foreign state control"
        if (
            found_by == {OWNER}
            and types & classes["structure"]
            and not any(item.best(p) for p in LEADERS)
            # The company that runs a structure is mostly classed as both.
            and not any(
                BUSINESS in above and not above & classes["structure"]
                for q in item.current_qids("P31", self.today)
                if (above := self.types.get(q, set()))
            )
        ):
            return None, "a structure the state owns"
        countries = item.current_qids("P17", self.today)
        if not countries or countries - self.country_qids:
            return None, "missing or conflicting country"
        if any(
            not c.time or c.time <= self.today.isoformat()[: len(c.time)]
            for p in ("P576", "P582")
            for c in item.best(p)
        ):
            return None, "dissolved or uncertain dissolution"
        if types & {PARTY, SPORTS}:
            area, reason = self._member_body(item, types, owners)
        elif found_by == {MARKED} and not types & {SOE, MUNICIPAL}:
            return None, "no current state enterprise type"
        elif found_by <= LINKED.keys() and not self.parents(item):
            return None, "no current owner or parent"
        else:
            area, reason = self._public_body(item, types, owners)
        linked = bool(self.parents(item) | item.current_qids("P1001", self.today))
        if area == self.root and (types & {PARTY, SPORTS} or not linked):
            towns = bool(types & {SOE, MUNICIPAL})
            if name := self.named_place(item, towns):
                return None, f"may belong to {name}, which is in its name"
        return area, reason

    def _member_body(
        self, item: Item, types: set[str], owners: dict[str, Item]
    ) -> tuple[str | None, str]:
        """Place a party or sports body. A branch has to name the region it is for."""
        # P361 can also denote an electoral alliance or an umbrella of federations.
        kinds = types & {PARTY, SPORTS}
        # An international federation above it doesn't make a national one a branch.
        above = {
            q
            for q in item.current_qids("P749", self.today)
            if not (parent := owners.get(q))
            or parent.current_qids("P17", self.today) & self.country_qids
        } | {
            q
            for q in item.current_qids("P361", self.today)
            if (parent := owners.get(q))
            and orgs.types(parent, self.today, self.types) & kinds
        }
        stated = item.current_qids("P1001", self.today)
        local = stated - self.country_qids
        if PARTY in types and not stated:
            # P131 is often just the place of the office, as it always is for a
            # federation. It only counts if the party is named after that place.
            seats = item.current_qids("P131", self.today) - self.country_qids
            local = {q for q in seats if self.named_place(item, True, [q])}
            if seats and not local:
                return None, "may only have its office in " + " ".join(sorted(seats))
        if above and not local:
            return None, "branch without a territory"
        if local - self.areas.keys() or len({self.areas[q].id for q in local}) > 1:
            return None, "unknown or competing jurisdiction"
        return min(local, default=self.root), ""

    def _public_body(
        self, item: Item, types: set[str], owners: dict[str, Item]
    ) -> tuple[str | None, str]:
        local = reviewed_classes()["local"]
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
                and not (types & (local | {MUNICIPAL}))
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
        if types & local and self.areas[territory].is_country:
            return None, "unresolved local control"
        if MUNICIPAL in types and self.areas[territory].level.value not in {
            "municipal",
            "submunicipal",
        }:
            return None, "unresolved municipal control"
        return territory, ""
