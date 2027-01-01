"""Find what may be a state body, a party or a sports body on Wikidata, worldwide."""

import csv
import logging
from collections import defaultdict
from collections.abc import Callable
from datetime import timedelta
from functools import cache
from pathlib import Path

from httpx2 import HTTPError
from pepkit.wikidata import SparqlClient
from pepkit.wikidata.orgs import typed, values_for

log = logging.getLogger(__name__)

SOE = "Q270791"
MUNICIPAL = "Q1780371"
PARTY = "Q7278"
SPORTS = "Q2485448"
ORGANISATION = "Q43229"
BUSINESS = "Q4830453"
STATUTORY = {"Q66344", "Q1639780", "Q1126006"}  # central bank, regulator, broadcaster
# Classes of the public bodies that own or direct others.
GOVERNMENT = {"Q192350", "Q7188", "Q327333", "Q35798"}
# CEO, director, chair, secretary-general, supervisory board, board.
LEADERS = ("P169", "P1037", "P488", "P3975", "P5052", "P3320")
# What makes a body a candidate, as the report names it.
MARKED, PARENT, OWNER = "marked", "parent", "owner"
LINKED = {PARENT: "P749", OWNER: "P127"}

# Why an item was found, by its QID, for each country that its P17 names.
type Found = dict[str, dict[str, set[str]]]


@cache
def reviewed_classes() -> dict[str, set[str]]:
    """Return the classes that decide what happens to a body, by their use."""
    path = Path(__file__).with_name("data") / "classes.csv"
    found: dict[str, set[str]] = defaultdict(set)
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            found[row["use"]].add(row["qid"])
    return dict(found)


def _queries() -> dict[str, str]:
    dropped = values_for(reviewed_classes()["drop"])
    led = "|".join(f"wdt:{p}" for p in LEADERS)

    def query(*patterns: str) -> str:
        return f"""SELECT DISTINCT ?item ?country WHERE {{
  {"\n  ".join(patterns)}
  ?item wdt:P17 ?country .
  MINUS {{ ?item wdt:P576 ?dissolved }}
  MINUS {{ VALUES ?drop {{ {dropped} }} ?item wdt:P31/wdt:P279* ?drop }}
}}"""

    def under(roots: set[str]) -> str:
        return f"VALUES ?root {{ {values_for(roots)} }} ?item wdt:P31/wdt:P279* ?root ."

    def linked(prop: str) -> str:
        # Countries and regions have ISO codes. Without the last line, this lists every
        # road and castle that a state owns.
        return f"""{{ ?public wdt:P297|wdt:P300 ?code }} UNION {{
    VALUES ?kind {{ {values_for(GOVERNMENT)} }} ?public wdt:P31 ?kind }}
  ?item p:{prop} ?statement . ?statement ps:{prop} ?public .
  {under({ORGANISATION})}"""

    leader = f"{{ SELECT DISTINCT ?item WHERE {{ ?item {led} ?leader }} }}"
    return {
        **{name: query(linked(prop)) for name, prop in LINKED.items()},
        "statutory": query(under(STATUTORY)),
        "party": query(under({PARTY}), leader),
        "sports": query(under({SPORTS}), leader),
    }


def discover(
    service: SparqlClient, dump: SparqlClient, age: timedelta
) -> tuple[Found, list[str]]:
    """List the candidates of every country, and the searches that failed.

    A failed search leaves a gap and doesn't stop the others. The dump can be days old,
    so each item is checked again before it is used.
    """
    found: Found = defaultdict(lambda: defaultdict(set))
    failed = []

    def marked() -> None:
        for country, items in typed({SOE, MUNICIPAL}, service, age).items():
            for qid in items:
                found[country][qid].add(MARKED)

    def search(name: str, query: str) -> None:
        for row in dump.select(query, age):
            item, country = row["item"].item_id, row["country"].item_id
            if item and country:
                found[country][item].add(name)

    searches: dict[str, Callable[[], None]] = {MARKED: marked}
    for name, query in _queries().items():
        searches[name] = lambda name=name, query=query: search(name, query)  # type: ignore[misc]
    for name, run in searches.items():
        try:
            run()
        except (RuntimeError, ValueError, KeyError, HTTPError) as exc:
            log.error("The search for %s bodies failed: %s", name, exc)
            failed.append(name)
    return found, failed
