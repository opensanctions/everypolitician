"""Import a person by Wikidata QID and optionally their terms in office.

Run python -m jobs.wd_person Q7747 with a data-viewer and data-editor token.
"""

import argparse
import logging
import os

from cadet import CadreClient, NotFound, RecordRef
from httpx2 import Client
from pepkit import Cache
from pepkit.wikidata import Item, WikidataClient

from jobs.wd_person.positions import Offices, check_tenures, collect, publish_offices
from jobs.wikidata.facts import ORIGIN as ORIGIN
from jobs.wikidata.facts import Facts, write_record
from jobs.wikidata.person import MANAGED
from jobs.wikidata.person import person_facts as person_facts

log = logging.getLogger("jobs.wd_person")


def publish(
    client: CadreClient, item: Item, facts: Facts, offices: Offices | None = None
) -> int:
    """Refresh this job's contribution while preserving facts from other sources."""
    ref = client.ref("wikidata", item.qid)
    also: list[RecordRef] = []
    if item.requested != item.qid:
        also.append(client.ref("wikidata", item.requested))
    ids: set[int] = set()
    if also or offices is not None:
        for key in [ref, *also]:
            try:
                ids.add(client.get_person(key).id)
            except NotFound:
                pass
        if len(ids) > 1:
            raise RuntimeError(
                f"Redirect would merge different people: {item.requested}, {item.qid}"
            )
    if offices is not None:
        existing = check_tenures(client, item, next(iter(ids), None), offices)
    author = client.get("me").json()["id"]
    response, retired = write_record(
        client, author, "persons", ref, {"facts": facts, "same_as": also}, MANAGED
    )
    person = response.json()
    log.info(
        "%s person %s (%s), %d facts sent, %d retired",
        "Created" if response.status_code == 201 else "Updated",
        person["id"],
        item.qid,
        sum(map(len, facts.values())),
        retired,
    )
    if offices is not None:
        publish_offices(client, offices, author, existing)
    return int(person["id"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("qid")
    parser.add_argument(
        "--positions",
        action="store_true",
        help="Import P39 positions and tenures for offices with a known territory.",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Reread the person and all linked items from Wikidata.",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    if not os.environ.get("CADRE_API_TOKEN"):
        raise SystemExit("CADRE_API_TOKEN is not set")
    with Cache() as cache, Client(timeout=60) as http, CadreClient() as client:
        wd = WikidataClient(cache, http, refresh=args.refresh)
        item = wd.fetch_item(args.qid)
        if item is None or not (facts := person_facts(wd, item)):
            log.info("Skipped %s, no named human found", args.qid)
            return
        offices = collect(client, wd, item) if args.positions else None
        publish(client, item, facts, offices)
