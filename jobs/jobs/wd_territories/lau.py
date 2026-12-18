"""Use Eurostat rosters to spot gaps without adding or changing territories."""

import csv
from collections import Counter, defaultdict
from pathlib import Path
from typing import NamedTuple

from jobs.wd_territories.inventory import Unit
from jobs.wd_territories.spec import Spec


class LocalArea(NamedTuple):
    name: str
    period: str
    population: int | None


def read(spec: Spec, directory: Path) -> dict[str, LocalArea]:
    """Read a national worksheet exported as CSV, preserving padded codes."""
    if not spec.lau:
        raise ValueError(f"No LAU identifier configured for {spec.country}")
    path = directory / f"{spec.country}.csv"
    prefix = f"{spec.country.upper()}_"
    areas: dict[str, LocalArea] = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        header = stream.readline()
        stream.seek(0)
        reader = csv.DictReader(stream, delimiter=";" if ";" in header else ",")
        reader.fieldnames = [
            name.strip().upper().replace(" ", "_") for name in reader.fieldnames or []
        ]
        if not {"EU_LAU_CODE", "LAU_NAME_NATIONAL"}.issubset(reader.fieldnames):
            raise ValueError(f"Missing LAU code or name column in {path}")
        for row in reader:
            raw = (row["EU_LAU_CODE"] or "").strip()
            code = raw.removeprefix(prefix)
            if not raw.startswith(prefix) or not code or code in areas:
                raise ValueError(f"Invalid or duplicate LAU code {raw!r} in {path}")
            pop = (row.get("POPULATION") or "").strip()
            areas[code] = LocalArea(
                row["LAU_NAME_NATIONAL"],
                row.get("PERIOD", ""),
                int(pop) if pop.isdecimal() else None,
            )
    if not areas:
        raise ValueError(f"Empty roster {path}")
    return areas


def compare(
    spec: Spec, rows: list[Unit], areas: dict[str, LocalArea], path: Path
) -> Counter[str]:
    """Report each side of the join, keeping duplicate and missing codes visible."""
    rule = spec.lau
    assert rule is not None
    by_code: dict[str, list[Unit]] = defaultdict(list)
    counts: Counter[str] = Counter()
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "code",
                "name",
                "period",
                "population",
                "qid",
                "label",
                "wikidata_population",
                "result",
                "note",
            ]
        )

        def emit(code: str, unit: Unit | None, result: str, note: str = "") -> None:
            area = areas.get(code, LocalArea("", "", None))
            if (
                result == "matched"
                and unit
                and unit.population is not None
                and area.population is not None
                and (unit.population >= 50000) != (area.population >= 50000)
            ):
                note = "different sides of 50000"
            writer.writerow(
                [
                    code,
                    *area,
                    unit.qid if unit else "",
                    unit.label if unit else "",
                    unit.population if unit else None,
                    result,
                    note,
                ]
            )
            counts[result] += 1

        for u in rows:
            if u.issue or u.status != "active":
                continue
            if u.qid not in rule.include and spec.kinds[u.kind].level != "municipal":
                continue
            codes = {
                c.removeprefix(rule.prefix)
                for c in u.codes.get(rule.identifier, set())
                if c.startswith(rule.prefix) and c != rule.prefix
            }
            if len(codes) != 1:
                emit(
                    "",
                    u,
                    "ambiguous code" if codes else "no code",
                    " ".join(sorted(codes)),
                )
            else:
                by_code[next(iter(codes))].append(u)
        for code in sorted(areas.keys() | by_code.keys()):
            units = by_code.get(code, [])
            if not units:
                if code in rule.exclude:
                    emit(code, None, "excluded", rule.exclude[code])
                else:
                    emit(code, None, "official only")
            for u in units:
                if len(units) > 1:
                    emit(code, u, "duplicate code")
                elif code in rule.exclude:
                    emit(code, u, "exclusion conflict", rule.exclude[code])
                else:
                    emit(code, u, "matched" if code in areas else "inventory only")
    return counts
