"""Open the clients a Wikidata job needs to read sources and write to cadre."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cached_property

from cadet import CadreClient, Territory
from httpx2 import Client

from pepkit.cache import Cache
from pepkit.requests import PacedTransport
from pepkit.wikidata import SparqlClient, WikidataClient


@dataclass
class Session:
    """The cadre, Wikidata and SPARQL clients of one run, and its cadre account."""

    client: CadreClient
    wd: WikidataClient
    service: SparqlClient
    author: int

    @cached_property
    def territories(self) -> list[Territory]:
        return list(self.client.all_territories())


@contextmanager
def session(refresh: bool) -> Iterator[Session]:
    """Open the cache and clients for a run; `refresh` refetches Wikidata items.

    The cache is `PEPKIT_DATABASE_URL`, and cadet reads its own `CADRE_API_URL`
    and `CADRE_API_TOKEN`.
    """
    database = os.getenv("PEPKIT_DATABASE_URL") or "postgresql+psycopg:///pepkit"
    with (
        Cache(database) as cache,
        CadreClient(transport=PacedTransport(cache, interval=0.2)) as client,
        Client(timeout=80) as http,
    ):
        wd = WikidataClient(cache, http, refresh=refresh)
        service = SparqlClient(cache, http)
        author = client.get("me").json()["id"]
        yield Session(client, wd, service, author)
