"""Common preview and publication options for Wikidata leadership jobs."""

import argparse
import logging
import os
import sys
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from cadet import CadreClient, Territory
from httpx2 import Client
from pepkit import Cache
from pepkit.requests import PacedTransport
from pepkit.sparql import SparqlClient
from pepkit.tenures import Body
from pepkit.wikidata import WikidataClient

from jobs.wikidata.publish import Publisher
from jobs.wikidata.report import Report, publish_bodies


@dataclass
class Session:
    client: CadreClient
    wd: WikidataClient
    service: SparqlClient
    author: int

    @cached_property
    def territories(self) -> list[Territory]:
        return list(self.client.all_territories())


@contextmanager
def session(refresh: bool) -> Iterator[Session]:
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


@contextmanager
def csv_report(
    output: Path | None, code: str, index: int, column: str = "body"
) -> Iterator[Report]:
    with (
        (output / f"{code}.csv").open("w", encoding="utf-8", newline="")
        if output
        else nullcontext(sys.stdout)
    ) as stream:
        yield Report(
            code,
            stream,
            header=bool(output) or index == 0,
            body_column=column,
            output=output / code if output else None,
        )


Discover = Callable[
    [Session, Report, set[str]],
    tuple[Publisher, dict[str, Body]],
]


def run(
    description: str | None, scopes: Iterable[str], discover: Discover, all_flag: str
) -> None:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("scopes", nargs="*", type=str.lower)
    parser.add_argument(all_flag, action="store_true", dest="all")
    parser.add_argument("--body", action="append", metavar="QID", default=[])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="Publish to cadre")
    mode.add_argument("--dry-run", action="store_true", help="Preview only (default)")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--output", type=Path, help="Directory for a CSV per scope")
    args = parser.parse_args()
    codes = sorted(set(scopes))
    if bool(args.scopes) == args.all or set(args.scopes) - set(codes):
        parser.error(f"Choose from {', '.join(codes)} or {all_flag}")
    if args.body and len(args.scopes) != 1:
        parser.error("--body requires one scope")
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required to inspect cadre")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    with session(args.refresh) as api:
        for i, code in enumerate(codes if args.all else dict.fromkeys(args.scopes)):
            with csv_report(args.output, code, i) as report:
                job, bodies = discover(api, report, set(args.body))
                publish_bodies(
                    api.client,
                    api.wd,
                    api.service,
                    job,
                    bodies,
                    report,
                    api.author,
                    not args.write,
                    require_holder=True,
                )


def select(candidates: set[str], selected: set[str]) -> list[str]:
    if missing := selected - candidates:
        raise ValueError(f"Outside the candidate set: {sorted(missing)}")
    return sorted(selected or candidates)
