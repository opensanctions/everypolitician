"""Plan and report a set of Wikidata bodies before publishing each through cadet."""

import csv
import logging
import sys
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TextIO

from cadet import CadreClient

from pepkit.cadre.facts import Facts
from pepkit.cadre.names import name_offices
from pepkit.cadre.publish import Conflict, Publication, Publisher, linked_items, prepare
from pepkit.llm import Inference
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
    ):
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

    def records(self, body: Body, plan: Publication, write: bool) -> None:
        item = body.item
        decision = "published" if write else "planned"
        self.row(
            "body",
            item.qid,
            decision if plan.brings_body else "known",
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
    write: bool,
    review: Callable[[Body], None] | None = None,
    *,
    llm: Inference,
    model: str,
    require_holder: bool = False,
) -> None:
    """Research, plan and report bodies, publishing them if `write`.

    `model` names the positions that Wikidata has no item for.
    """
    collect(wd, service, bodies)
    name_offices(llm, model, wd, job, bodies.values())
    offices = [o for b in bodies.values() for o in b.offices.values()]
    linked = linked_items(wd, (t for o in offices for t in o.terms))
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
            if write:
                plan.publish(client, author)
            report.records(body, plan, write)
        for evidence, reason in body.issues:
            report.row("review", body.item.qid, reason, evidence, name=label(body.item))
    log.info("%s: %s", report.code, dict(report.counts))


@contextmanager
def csv_stream(path: Path | None) -> Iterator[TextIO]:
    """Open a file to write CSV to, or stdout when the user named none."""
    if path is None:
        yield sys.stdout
        return
    with path.open("w", encoding="utf-8", newline="") as stream:
        yield stream


@contextmanager
def csv_report(
    output: Path | None, code: str, index: int, column: str = "body"
) -> Iterator[Report]:
    """Open the report for one scope: a CSV per scope in `output`, else stdout.

    On stdout only the first scope (`index` 0) writes the header.
    """
    with csv_stream(output / f"{code}.csv" if output else None) as stream:
        yield Report(
            code,
            stream,
            header=bool(output) or index == 0,
            body_column=column,
        )
