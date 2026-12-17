"""Fetch complete Wikidata items for jobs that follow claims across many QIDs."""

from collections.abc import Iterable
from datetime import timedelta
from itertools import batched
from typing import Any

from httpx2 import Client
from rigour.ids.wikidata import is_qid

from pepkit.cache import Cache
from pepkit.requests import request
from pepkit.wikidata.model import Item

API = "https://www.wikidata.org/w/api.php"
PROPS = "info|sitelinks/urls|aliases|labels|descriptions|claims"


class MissingLink(RuntimeError):
    """A confirmed missing linked item makes a record unsafe to refresh."""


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
