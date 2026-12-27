"""Plan and report a set of Wikidata bodies before publishing each through cadet."""

import csv
import logging
import sys
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import TextIO

from cadet import CadreClient

from pepkit.cadre.evidence import write_evidence
from pepkit.cadre.facts import Facts
from pepkit.cadre.person import LINKS as BIO_LINKS
from pepkit.cadre.publish import Conflict, Publication, Publisher, prepare
from pepkit.cadre.terms import LINKED
from pepkit.wikidata import SparqlClient, WikidataClient, label
from pepkit.wikidata.tenures import Body, collect

log = logging.getLogger(__name__)


def _values(facts: Facts, field: str) -> str:
    return " | ".join(f["value"] for f in facts.get(field, []))


class Report:
    """Write one CSV row per planned record and review item of a scope."""

    def __init__(
        self,
        code: str,
        stream: TextIO,
        header: bool = True,
        *,
        body_column: str = "body",
        output: Path | None = None,
    ):
        self.output = output
        self.ids: dict[str, int] = {}
        self.positions: dict[tuple[str, str], int] = {}
        self.code = code
        self.writer = csv.writer(stream)
        self.counts: Counter[str] = Counter()
        if header:
            self.writer.writerow(
                [
                    "country",
                    "kind",
                    body_column,
                    "label",
                    "area",
                    "role",
                    "holder",
                    "namespace",
                    "key",
                    "evidence",
                    "decision",
                    "cadre_id",
                    "start",
                    "end",
                    "date",
                ]
            )

    def row(
        self,
        kind: str,
        key: str,
        decision: str,
        evidence: str = "",
        *,
        name: str = "",
        area: str = "",
        role: str = "",
        holder: str = "",
        namespace: str = "",
        record: str = "",
        cadre_id: int | None = None,
        dates: tuple[str, str, str] = ("", "", ""),
    ) -> None:
        if cadre_id:
            if kind == "tenure":
                self.ids[record] = cadre_id
            if kind == "position":
                self.positions[key, role] = cadre_id
        self.counts[kind] += 1
        self.writer.writerow(
            [
                self.code,
                kind,
                key,
                name,
                area,
                role,
                holder,
                namespace,
                record,
                evidence,
                decision,
                cadre_id,
                *dates,
            ]
        )

    def records(self, body: Body, plan: Publication, dry_run: bool) -> None:
        item = body.item
        decision = "planned" if dry_run else "published"
        self.row(
            "body",
            item.qid,
            decision,
            item.revision_url,
            name=label(item),
            area=body.area,
            namespace="wikidata",
            record=item.qid,
            cadre_id=plan.body.existing,
        )
        for role, position in plan.positions.items():
            facts = position.data["facts"]
            names = facts.get("name") or facts["alias"]
            name = next((n for n in names if n["lang"] == "eng"), names[0])
            self.row(
                "position",
                item.qid,
                decision,
                name["source_url"],
                name=name["value"],
                area=body.area,
                role=role,
                namespace=position.ref.namespace,
                record=position.ref.key,
                cadre_id=position.existing,
            )
        for term in plan.tenures:
            data = term.data
            role = next(
                k for k, v in plan.positions.items() if v.ref == data["position"]
            )

            facts = data["facts"]
            self.row(
                "tenure",
                item.qid,
                decision,
                next(iter(facts.values()))[0]["source_url"],
                role=role,
                holder=data["person"].key,
                namespace=term.ref.namespace,
                record=term.ref.key,
                cadre_id=term.existing,
                dates=(
                    _values(facts, "startDate"),
                    _values(facts, "endDate"),
                    _values(facts, "date"),
                ),
            )


def publish_bodies(
    client: CadreClient,
    wd: WikidataClient,
    service: SparqlClient,
    job: Publisher,
    bodies: dict[str, Body],
    report: Report,
    author: int,
    dry_run: bool,
    review: Callable[[Body], None] | None = None,
    *,
    require_holder: bool = False,
) -> None:
    """Research, plan and report bodies, publishing them unless `dry_run`."""
    research = collect(wd, service, bodies)
    terms = [t for b in bodies.values() for o in b.offices.values() for t in o.terms]
    keys = {q for t in terms for p in LINKED for q in t.claim.qualifier_qids(p)}
    keys.update(q for t in terms for p in BIO_LINKS for q in t.holder.qids(p))
    linked = wd.fetch_items(sorted(keys))
    for body in bodies.values():
        if review:
            review(body)
        try:
            if require_holder and not any(o.terms for o in body.offices.values()):
                raise Conflict("no qualifying leadership statements")
            plan = prepare(client, wd, job, body, linked)
            if require_holder and not plan.tenures:
                raise Conflict("no publishable leadership statements")
        except Conflict as exc:
            body.issue(body.item.revision_url, str(exc))
        else:
            if not dry_run:
                plan.publish(client, author)
            report.records(body, plan, dry_run)
        for evidence, reason in body.issues:
            report.row("review", body.item.qid, reason, evidence, name=label(body.item))
    if report.output:
        write_evidence(
            report.output,
            report.code,
            research,
            dict.fromkeys(bodies, job),
            report.ids,
            report.positions,
        )
    log.info("%s: %s", report.code, dict(report.counts))


@contextmanager
def csv_report(
    output: Path | None, code: str, index: int, column: str = "body"
) -> Iterator[Report]:
    """Open the report for one scope: a CSV per scope in `output`, else stdout.

    On stdout only the first scope (`index` 0) writes the header.
    """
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
