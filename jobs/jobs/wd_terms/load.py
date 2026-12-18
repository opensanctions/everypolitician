"""Add the committed Wikidata terms to cadre's body calendars.

Previews by default; `--write` adds the terms. A body is found by its
`wikidata` record; rows for bodies cadre doesn't hold are reported.
"""

import argparse
import csv
import logging
import os
import sys
from collections import Counter

from cadet import CadreClient, Conflict, InvalidWrite
from pepkit.cadre.client import connect
from pepkit.parallel import parallel_map
from pepkit.refdata import refdata_path

log = logging.getLogger("jobs.wd_terms.load")


def add(client: CadreClient, body: int, row: dict[str, str]) -> str:
    try:
        client.post(
            f"bodies/{body}/terms",
            {
                "start_date": row["start_date"],
                "end_date": row["end_date"],
                "label": row["label"] or None,
                "source_url": row["source_url"],
            },
        )
        return "added"
    except Conflict:
        return "conflict"
    except InvalidWrite as exc:
        log.warning("%s on %s: %s", row["source_url"], body, exc)
        return "invalid"


def load(client: CadreClient, write: bool) -> None:
    cadre = {
        r.key: body.id
        for body in client.all_bodies()
        for r in body.records
        if r.namespace == "wikidata"
    }
    with refdata_path("terms.csv").open(encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        columns = [*(reader.fieldnames or []), "cadre_body", "status"]
    for row in rows:
        body = cadre.get(row["body_qid"])
        row["cadre_body"] = str(body or "")
        row["status"] = "add" if body else "no-body"
    if write:
        todo = [r for r in rows if r["cadre_body"]]
        statuses = parallel_map(lambda r: add(client, int(r["cadre_body"]), r), todo)
        for row, status in zip(todo, statuses, strict=True):
            row["status"] = status
    writer = csv.DictWriter(sys.stdout, columns)
    writer.writeheader()
    writer.writerows(rows)
    for status, count in sorted(Counter(r["status"] for r in rows).items()):
        log.info("%s: %d", status, count)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Add the terms to cadre")
    args = parser.parse_args()
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    with connect() as client:
        load(client, args.write)
