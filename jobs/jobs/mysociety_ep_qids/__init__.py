"""Attach the Wikidata QIDs OpenSanctions resolved for EveryPolitician's persons.

OpenSanctions' own import of EveryPolitician has been through entity resolution since
2019, and links far more of its persons to Wikidata than mySociety's data does. Those
QIDs EP lacks are in `mysociety-ep-qids.csv`, a one-off extract of the export;
this writes each to its `mysociety-ep` person, as a `wikidata` record and a
`wikidataId` fact. A QID Wikidata has since redirected is there too, at rank
`deprecated`, beside its target. Persons cadre does not hold, because `mysociety_ep`
skipped them or has not run for their country, are left out.

The job refuses to run against production; the README says why.

The job runs as an account with the `data-editor` role, whose secret it sends as
`CADRE_API_TOKEN`.
"""

import csv
import logging
import os
from collections import Counter, defaultdict
from pathlib import Path

from cadet import NotFound, RecordRef
from pepkit.cadre.client import connect, refuse_production

log = logging.getLogger("jobs.mysociety_ep_qids")

SOURCE_URL = (
    "https://data.opensanctions.org/artifacts/everypolitician/"
    "20261123150900-buk/entities.ftm.json"
)
# The namespace mysociety_ep writes its people under.
NAMESPACE = "mysociety-ep"
MAPPING = Path(__file__).with_name("mysociety-ep-qids.csv")


def main() -> None:
    refuse_production(
        "wrong QIDs were corrected there, and this job would attach them again."
    )
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    if not os.environ.get("CADRE_API_TOKEN"):
        raise SystemExit("CADRE_API_TOKEN is not set")
    ranks: dict[str, dict[str, str]] = defaultdict(dict)
    with MAPPING.open(newline="") as fh:
        for row in csv.DictReader(fh):
            ranks[row["person_id"]][row["qid"]] = row["rank"]
    counts: Counter[str] = Counter()
    with connect() as client:
        for person_id, qids in ranks.items():
            person = RecordRef(namespace=NAMESPACE, key=f"person-{person_id}")
            try:
                client.get_person(person)
            except NotFound:
                counts["persons_missing"] += 1
                continue
            payload = {
                "same_as": [RecordRef(namespace="wikidata", key=q) for q in qids],
                "facts": {
                    "wikidataId": [
                        {"value": q, "source_url": SOURCE_URL, "rank": rank}
                        for q, rank in qids.items()
                    ]
                },
            }
            client.write("persons", person, payload)
            counts["persons"] += 1
            counts.update(qids.values())
    log.info(
        "QIDs written: %s", ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
    )
