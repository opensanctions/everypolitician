"""Read complete Wikidata items for jobs that follow claims across many QIDs."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from itertools import batched
from typing import Any

from followthemoney.types import registry
from httpx2 import Client
from rigour.ids.wikidata import is_qid
from rigour.urls import clean_url

from pepkit.cache import Cache
from pepkit.requests import request

API = "https://www.wikidata.org/w/api.php"
PROPS = "info|sitelinks/urls|aliases|labels|descriptions|claims"


def languages(values: Iterable[tuple[str, str]]) -> Iterator[tuple[str, str]]:
    """Keep multilingual text in the language codes accepted by cadre."""
    for language, value in values:
        if (lang := registry.language.clean(language)) is not None:
            yield lang, value


@dataclass(frozen=True)
class Claim:
    """Keep the original statement available for qualifiers and references."""

    data: dict[str, Any]

    @property
    def statement_id(self) -> str | None:
        """Identify the same statement across corrections to its value or qualifiers."""
        key = self.data.get("id")
        return key if isinstance(key, str) and key else None

    @property
    def reference_url(self) -> str | None:
        """Return the first web citation in Wikidata's reference order."""
        for reference in self.data.get("references", []):
            for snak in reference.get("snaks", {}).get("P854", []):
                value = snak.get("datavalue", {}).get("value")
                if not isinstance(value, str):
                    continue
                url = value.strip()
                if url.lower().startswith(("http://", "https://")) and clean_url(url):
                    return url
        return None

    @property
    def rank(self) -> str:
        return str(self.data["rank"])

    @property
    def value(self) -> Any:
        return self.data["mainsnak"].get("datavalue", {}).get("value")

    @property
    def qid(self) -> str | None:
        value = self.value
        qid = value.get("id") if isinstance(value, dict) else None
        return qid if isinstance(qid, str) and is_qid(qid) else None

    @property
    def time(self) -> str | None:
        """Keep the precision stated by Wikidata for Gregorian calendar dates."""
        value = self.value
        if not isinstance(value, dict):
            return None
        raw = value.get("time")
        if not isinstance(raw, str) or not raw.startswith("+"):
            return None
        if not value.get("calendarmodel", "").endswith("/Q1985727"):
            return None
        length = {9: 4, 10: 7, 11: 10}.get(value["precision"])
        if length is None or raw[5:6] != "-":
            return None
        prefix = raw[1 : length + 1]
        try:
            date.fromisoformat(prefix + "0000-01-01"[length:])
        except ValueError:
            return None
        return prefix

    def dates(self, prop: str) -> Iterator[str]:
        """Read the dates qualifying a statement at their original precision."""
        for snak in self.data.get("qualifiers", {}).get(prop, []):
            if (value := Claim({"mainsnak": snak}).time) is not None:
                yield value

    def qualifier_qids(self, prop: str) -> Iterator[str]:
        """Follow item links that qualify this statement."""
        for snak in self.data.get("qualifiers", {}).get(prop, []):
            if (qid := Claim({"mainsnak": snak}).qid) is not None:
                yield qid

    def current(self, today: date) -> bool:
        """Exclude assertions with an elapsed end or a future start."""
        day = today.isoformat()
        return (
            self.rank != "deprecated"
            and all(s <= day[: len(s)] for s in self.dates("P580"))
            and all(e >= day[: len(e)] for e in self.dates("P582"))
        )


def statement_key(claim: Claim) -> str | None:
    """Keep a term's record key stable when Wikidata corrects its dates."""
    owner, _, suffix = (claim.statement_id or "").partition("$")
    # Older GUIDs can start with a lowercase q. Keep the opaque suffix intact.
    owner = owner.upper()
    key = f"{owner}-{suffix}"
    if not is_qid(owner) or not suffix or not registry.entity.validate(key):
        return None
    return key


@dataclass(frozen=True)
class Item:
    """Read an entity in the context of the QID a source supplied."""

    requested: str
    data: dict[str, Any]

    @property
    def qid(self) -> str:
        """Return the canonical QID, which may differ after a Wikidata merge."""
        return str(self.data["id"])

    @property
    def revision_url(self) -> str:
        """Cite the exact version of the item that supplied a fact."""
        return (
            f"https://www.wikidata.org/wiki/{self.qid}?oldid={self.data['lastrevid']}"
        )

    @property
    def labels(self) -> Iterator[tuple[str, str]]:
        for label in self.data["labels"].values():
            yield label["language"], label["value"]

    @property
    def aliases(self) -> Iterator[tuple[str, str]]:
        for aliases in self.data["aliases"].values():
            for alias in aliases:
                yield alias["language"], alias["value"]

    def claims(self, prop: str) -> list[Claim]:
        """Return all statements, including deprecated ones, for inspection."""
        return [Claim(row) for row in self.data["claims"].get(prop, [])]

    def best(self, prop: str) -> list[Claim]:
        """Use normal statements only when no preferred statement exists."""
        claims = self.claims(prop)
        return [c for c in claims if c.rank == "preferred"] or [
            c for c in claims if c.rank == "normal"
        ]

    def qids(self, prop: str) -> Iterator[str]:
        """Follow item links at the best rank."""
        for claim in self.best(prop):
            if (qid := claim.qid) is not None:
                yield qid

    def current_qids(self, prop: str, today: date) -> set[str]:
        """Include all current links even when another link is preferred."""
        return {key for c in self.claims(prop) if c.current(today) and (key := c.qid)}

    def population(self) -> tuple[int | None, str | None]:
        """Return the most recent population at best rank and its observation date."""
        observations: list[tuple[str, int]] = []
        for claim in self.best("P1082"):
            if not isinstance(claim.value, dict):
                continue
            try:
                amount = Decimal(str(claim.value.get("amount")))
            except InvalidOperation:
                continue
            if (
                amount.is_finite()
                and amount >= 0
                and amount == amount.to_integral_value()
            ):
                observations.append((max(claim.dates("P585"), default=""), int(amount)))
        if not observations:
            return None, None
        latest = max(day for day, _ in observations)
        amounts = {n for day, n in observations if day == latest}
        return (amounts.pop() if len(amounts) == 1 else None), latest or None


class WikidataClient:
    """Share a cache and a synchronous HTTP session across a job's lookups."""

    def __init__(self, cache: Cache, http: Client, *, refresh: bool = False) -> None:
        self.cache = cache
        self.http = http
        self._refreshed: set[str] = set()
        self.max_age = timedelta(0) if refresh else timedelta(days=7)

    def fetch_item(self, qid: str) -> Item | None:
        return self.fetch_items([qid]).get(qid)

    def fetch_items(self, qids: Iterable[str]) -> dict[str, Item]:
        """Return items by requested QID. Omit confirmed misses and raise on errors."""
        keys = list(dict.fromkeys(qids))
        for key in keys:
            if not is_qid(key):
                raise ValueError(f"Invalid Wikidata QID: {key}")
        cached = keys if self.max_age else [k for k in keys if k in self._refreshed]
        items = self.cache.get_items(cached) if cached else {}
        for group in batched((key for key in keys if key not in items), 50):
            fetched = self._fetch(group)
            self.cache.put_items(fetched)
            items.update(fetched)
            if not self.max_age:
                self._refreshed.update(fetched)
        return {key: Item(key, items[key]) for key in keys if key in items}

    def _fetch(self, group: tuple[str, ...]) -> dict[str, dict[str, Any]]:
        params = {
            "action": "wbgetentities",
            "ids": "|".join(group),
            "props": PROPS,
            "format": "json",
        }
        params["maxlag"] = "5"

        def parse(result: dict[str, Any]) -> dict[str, dict[str, Any]] | None:
            error = result.get("error", {})
            if error.get("code") == "no-such-entity":
                return None
            if not isinstance(result.get("entities"), dict):
                raise TypeError(f"Wikidata request failed: {error}")
            return _entities(group, result["entities"])

        items = request(self.cache, self.http, API, params, parse)
        if items is not None:
            return items
        # A deleted item can fail an entire batch under HTTP 200.
        if len(group) == 1:
            return {}
        mid = len(group) // 2
        return self._fetch(group[:mid]) | self._fetch(group[mid:])


def _entities(
    group: tuple[str, ...], entities: dict[str, dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    items = {}
    for key in group:
        entity = entities.get(key)
        if entity is not None and "missing" in entity:
            continue
        required = {
            "id",
            "lastrevid",
            "labels",
            "aliases",
            "claims",
            "sitelinks",
            "descriptions",
        }
        if not entity or not required.issubset(entity):
            raise RuntimeError(f"Incomplete Wikidata response for {key}")
        items[key] = entity
    return items
