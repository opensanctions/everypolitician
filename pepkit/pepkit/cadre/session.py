"""Open the clients a Wikidata job needs to read sources and write to cadre."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cached_property

from cadet import CadreClient, Territory
from httpx2 import Client

from pepkit.cache import Cache
from pepkit.cadre.client import connect
from pepkit.wikidata import SparqlClient, WikidataClient
from pepkit.wikidata.diplomacy import Diplomacy, load_diplomacy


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

    @cached_property
    def diplomacy(self) -> Diplomacy:
        return load_diplomacy(self.service, self.wd.max_age)


@contextmanager
def session(refresh: bool) -> Iterator[Session]:
    """Open the cache and clients for a run; `refresh` refetches Wikidata items.

    The cache and cadre client read their settings from the environment, as
    `Cache` and `connect` describe.
    """
    with (
        Cache() as cache,
        # Not spaced out, but a server that is asked too much is given a pause.
        connect(cache=cache, interval=0) as client,
        Client(timeout=80) as http,
    ):
        wd = WikidataClient(cache, http, refresh=refresh)
        service = SparqlClient(cache, http)
        author = client.get("me").json()["id"]
        yield Session(client, wd, service, author)
