"""Screen the international organisation register without publishing to cadre."""

import argparse
import csv
import os
from collections import defaultdict
from pathlib import Path

from followthemoney.util import make_entity_id
from httpx2 import Client
from pepkit import Cache
from pepkit.orgs import label
from pepkit.positions import SCOPE, links, office_links
from pepkit.sparql import SparqlClient
from pepkit.tenures import related_people
from pepkit.wikidata import WikidataClient


# gov.igo entries from zavod.shed.wikidata.igo.INTL_ORGS, December 2026.
def candidates() -> dict[str, dict[str, str]]:
    with Path(__file__).with_name("intl_orgs.csv").open(encoding="utf-8") as f:
        return {r["qid"]: r for r in csv.DictReader(f)}


def screen(wd: WikidataClient, service: SparqlClient, output: Path) -> None:
    registry = candidates()
    items = wd.fetch_items(sorted(registry))
    found = office_links(wd, service, items)
    keys = sorted({k for offices in found.values() for k in offices})
    offices = wd.fetch_items(keys)
    holders: dict[str, set[str]] = defaultdict(set)
    for row in service.batches(
        keys,
        lambda values: (
            f"""SELECT DISTINCT ?office ?person WHERE {{
        VALUES ?office {{ {values} }} ?person p:P39/ps:P39 ?office .
    }}"""
        ),
        wd.max_age,
    ):
        holders[row["office"].qid].add(row["person"].qid)
    related: dict[str, set[str]] = defaultdict(set)
    for row in related_people(wd, service, set(items), {"P108", "P2389", "P642"}):
        related[row["body"].qid].add(row["person"].qid)
    with (output / "people.csv").open("w", newline="") as people:
        queue = csv.writer(people)
        queue.writerow(["body", "person"])
        for q in sorted(related):
            for person in sorted(related[q]):
                queue.writerow([q, person])
    with (
        (output / "candidates.csv").open("w", newline="") as stream,
        (output / "offices.csv").open("w", newline="") as detail,
    ):
        summary = csv.writer(stream)
        summary.writerow(
            [
                "qid",
                "scope",
                "name",
                "revision",
                "properties",
                "offices",
                "people",
                "decision",
            ]
        )
        evidence = csv.writer(detail)
        evidence.writerow(
            [
                "body",
                "office",
                "title",
                "links",
                "directs",
                "P1308",
                "P39_candidates",
                "revision",
            ]
        )
        for q, r in registry.items():
            body = items.get(q)
            props = [
                p
                for p in ("P169", "P488", "P1037", "P3975", "P3320", "P5052")
                if body and links(body, (p,))
            ]
            for k in sorted(found.get(q, set())):
                office = offices.get(k)
                if not office:
                    evidence.writerow([q, k, "missing"])
                    continue
                via = [p for p in SCOPE if q in links(office, (p,))]
                if body and k in links(body, ("P2388",)):
                    via.append("P2388")
                evidence.writerow(
                    [
                        q,
                        k,
                        label(office),
                        " ".join(via),
                        " ".join(sorted(links(office, ("P2389",)))),
                        len(links(office, ("P1308",))),
                        len(holders[k]),
                        office.revision_url,
                    ]
                )
            count = len(found.get(q, set()))
            decision = (
                "missing"
                if not body
                else "redirect"
                if q != body.qid
                else "review"
                if count or props or related[q]
                else "no appointment paths"
            )
            summary.writerow(
                [
                    q,
                    r["scope"],
                    r["name"],
                    body.revision_url if body else "",
                    " ".join(props),
                    count,
                    len(related[q]),
                    decision,
                ]
            )


def compare_snapshot(output: Path, statements: Path) -> None:
    """Compare the screened bodies with zavod wd_soe's organisation-side roles."""
    roles = (
        "ceo",
        "director",
        "chair",
        "supervisory-chair",
        "supervisory-deputy-chair",
        "supervisory-member",
        "deputy-chair",
        "executive-member",
        "board-member",
        "managing-director",
        "secretary-general",
        "treasurer",
    )
    with (output / "candidates.csv").open() as f:
        rows = list(csv.DictReader(f))
    ids = {
        "wd-" + key: (r["qid"], role)
        for r in rows
        for role in roles
        if (key := make_entity_id(r["qid"], role, key_prefix="wd_soe"))
    }
    matched: dict[str, set[str]] = defaultdict(set)
    with statements.open(encoding="utf-8", newline="") as stream:
        for record in csv.DictReader(stream):
            if record["prop"] == "Position:name" and (
                match := ids.get(record["entity_id"])
            ):
                matched[match[0]].add(match[1])
    with (output / "comparison.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "body",
                "name",
                "zavod_roles",
                "direct_properties",
                "office_candidates",
                "person_candidates",
                "decision",
            ]
        )
        for r in rows:
            writer.writerow(
                [
                    r["qid"],
                    r["name"],
                    " ".join(sorted(matched[r["qid"]])),
                    r["properties"],
                    r["offices"],
                    r["people"],
                    r["decision"],
                ]
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--zavod-statements",
        type=Path,
        help="Local wd_soe statements.pack for comparison",
    )
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with (
        Cache(
            os.getenv("PEPKIT_DATABASE_URL") or "postgresql+psycopg:///pepkit"
        ) as cache,
        Client(timeout=80) as http,
    ):
        screen(
            WikidataClient(cache, http, refresh=args.refresh),
            SparqlClient(cache, http),
            args.output,
        )
    if args.zavod_statements:
        compare_snapshot(args.output, args.zavod_statements)
