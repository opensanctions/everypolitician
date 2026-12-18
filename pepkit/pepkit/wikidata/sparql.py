"""Discover candidate items for Wikidata jobs."""

from collections.abc import Callable, Iterable
from datetime import timedelta
from itertools import batched
from typing import Any

from httpx2 import Client
from pydantic import BaseModel, Field
from rigour.ids.wikidata import is_qid

from pepkit.cache import Cache
from pepkit.requests import QueryTimeout, request

WDQS = "https://query.wikidata.org/sparql"


QLEVER = "https://qlever.dev/api/wikidata"
PREFIXES = """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX p: <http://www.wikidata.org/prop/>
PREFIX ps: <http://www.wikidata.org/prop/statement/>
PREFIX pq: <http://www.wikidata.org/prop/qualifier/>
"""


class Value(BaseModel):
    """Preserve the type and language of a SPARQL binding."""

    type: str
    value: str
    lang: str | None = Field(default=None, alias="xml:lang")
    datatype: str | None = None

    @property
    def item_id(self) -> str | None:
        prefix = "http://www.wikidata.org/entity/"
        key = self.value.removeprefix(prefix)
        if self.type != "uri" or key == self.value or not is_qid(key):
            return None
        return key

    @property
    def qid(self) -> str:
        if key := self.item_id:
            return key
        raise ValueError(f"Expected a Wikidata item, got {self.value}")


class Results(BaseModel):
    bindings: list[dict[str, Value]]


class SparqlClient:
    """Share SELECT results between jobs using the same query service."""

    def __init__(self, cache: Cache, http: Client, endpoint: str = WDQS) -> None:
        self.cache = cache
        self.http = http
        self.endpoint = endpoint

    def select(
        self, query: str, max_age: timedelta = timedelta(days=7)
    ) -> list[dict[str, Value]]:
        cached = self.cache.get_query(self.endpoint, query, max_age)
        if cached is not None:
            return Results.model_validate(cached["results"]).bindings
        params = {"format": "json", "query": query}
        if self.endpoint == QLEVER:
            params = {"query": PREFIXES + query}

        def parse(data: dict[str, Any]) -> tuple[dict[str, Any], Results]:
            return data, Results.model_validate(data["results"])

        result, rows = request(
            self.cache, self.http, self.endpoint, params, parse, sparql=True
        )
        self.cache.put_query(self.endpoint, query, result)
        return rows.bindings

    def batches(
        self,
        qids: Iterable[str],
        query: Callable[[str], str],
        max_age: timedelta,
    ) -> list[dict[str, Value]]:
        """Bound reverse lookups and bisect inputs that exceed the service budget."""

        def run(keys: tuple[str, ...]) -> list[dict[str, Value]]:
            if not all(map(is_qid, keys)):
                raise ValueError("Invalid QID in VALUES")
            try:
                return self.select(
                    query(" ".join(f"wd:{key}" for key in keys)), max_age
                )
            except QueryTimeout:
                if len(keys) == 1:
                    raise
                mid = len(keys) // 2
                return run(keys[:mid]) + run(keys[mid:])

        return [row for group in batched(sorted(set(qids)), 40) for row in run(group)]

    def instances(
        self, kind: str, country: str, max_age: timedelta = timedelta(days=7)
    ) -> set[str]:
        """Discover direct instances, including normal-rank classes hidden by preferred ones."""
        if not is_qid(kind) or not is_qid(country):
            raise ValueError("Expected class and country QIDs")
        query = f"SELECT DISTINCT ?item WHERE {{ ?item p:P31/ps:P31 wd:{kind} ; wdt:P17 wd:{country} . }}"
        return {row["item"].qid for row in self.select(query, max_age)}
