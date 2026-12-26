"""Research outputs, independent of whether the source records were published."""

import csv
from collections import defaultdict
from collections.abc import Mapping
from contextlib import ExitStack
from pathlib import Path

from pepkit.cadre.publish import Publisher, namespace
from pepkit.wikidata import label, statement_key
from pepkit.wikidata.orgs import Organisation
from pepkit.wikidata.tenures import Research, comparisons

HEADERS = {
    "organisations": "body label area classification revision relationships",
    "positions": "body role office title alignment cadre_id",
    "appointments": "body role holder source namespace guid path capacity start end date evidence cadre_id",
    "reconciliation": "body role holder first second comparison first_id second_id outcome",
    "leads": "body evidence reason",
    "coverage": "job scope path people positions statements exclusive_people exclusive_positions stored_terms",
}


def write_evidence(
    output: Path,
    scope: str,
    result: Research,
    jobs: Mapping[str, Publisher],
    ids: dict[str, int],
    positions: dict[tuple[str, str], int],
) -> None:
    """Write the research reports of one scope as CSV files in `output`.

    `ids` and `positions` map published keys to cadre ids, so the reports show
    where each statement landed."""
    output.mkdir(parents=True, exist_ok=True)
    stats: dict[tuple[str, str], dict[str, set[str]]] = defaultdict(
        lambda: defaultdict(set)
    )
    paths: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    with ExitStack() as stack:
        writers = {}
        for name, header in HEADERS.items():
            f = stack.enter_context(
                (output / (name + ".csv")).open("w", encoding="utf-8", newline="")
            )
            writers[name] = csv.writer(f)
            writers[name].writerow(header.split())
        for q, b in result.bodies.items():
            edges = [
                f"{p}={c.qid or c.time or '?'}@{statement_key(c) or ''}"
                for p, c in Organisation(b.item).evidence()
            ]
            writers["organisations"].writerow(
                [
                    q,
                    label(b.item),
                    b.area,
                    jobs[q].body_type,
                    b.item.revision_url,
                    " | ".join(edges),
                ]
            )
            for e, reason in b.leads + b.issues:
                writers["leads"].writerow([q, e, reason])
        for e, reason in result.leads:
            writers["leads"].writerow(["", e, reason])
        for c, reason in result.skipped:
            writers["leads"].writerow(["", c.statement_id, reason])
        groups = [(q, o) for q, b in result.bodies.items() for o in b.offices.values()]
        groups.extend(("", o) for o in result.standalone.values())
        for q, o in groups:
            job = jobs.get(q)
            source = job.source if job else "wd_person"
            role = o.role.key
            writers["positions"].writerow(
                [
                    q,
                    role,
                    o.item.qid if o.item else "",
                    label(o.item) if o.item else o.role.title,
                    job.alignments.get(role) if job else None,
                    positions.get((q, role)),
                ]
            )
            for t in o.terms:
                ns = namespace(t.prop, job.seat_namespace if job else "")
                writers["appointments"].writerow(
                    [
                        q,
                        role,
                        t.holder.qid,
                        t.source.qid,
                        ns,
                        t.key,
                        " ".join(sorted(t.paths)),
                        t.capacity,
                        *[" | ".join(t.dates(p)) for p in ("P580", "P582", "P585")],
                        t.reference,
                        ids.get(t.key),
                    ]
                )
                for path in t.paths:
                    bucket = stats[source, path]
                    for dimension, value in (
                        ("people", t.holder.qid),
                        ("positions", q + "/" + role),
                        ("statements", t.key),
                    ):
                        paths[source, dimension, value].add(path)
                        bucket[dimension].add(value)
                    if t.key in ids:
                        bucket["terms"].add(str(ids[t.key]))
            for a, b_term, reason in comparisons(o):
                x, y = ids.get(a.key), ids.get(b_term.key)
                outcome = (
                    "unresolved"
                    if not x or not y
                    else "same tenure"
                    if x == y
                    else "distinct tenures"
                )
                if (
                    x
                    and x == y
                    and reason
                    in {
                        "inconsistent term dates",
                        "overlapping service",
                        "separate service",
                    }
                ):
                    outcome = "conflict inside stored tenure"
                writers["reconciliation"].writerow(
                    [q, role, a.holder.qid, a.key, b_term.key, reason, x, y, outcome]
                )
        for (src, path), counts in sorted(stats.items()):
            writers["coverage"].writerow(
                [
                    src,
                    scope,
                    path,
                    *[len(counts[k]) for k in ("people", "positions", "statements")],
                    *[
                        sum(len(paths[src, k, v]) == 1 for v in counts[k])
                        for k in ("people", "positions")
                    ],
                    len(counts["terms"]),
                ]
            )
