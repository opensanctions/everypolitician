"""Read what a zavod dataset last published, by the source's own entity IDs."""

import json
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, NamedTuple

import duckdb
from httpx2 import Client
from rigour.ids.wikidata import is_qid

ARTIFACTS = "https://data.opensanctions.org/artifacts"
QUERY = """
    SELECT entity_id, "schema", prop, value, lang, original_value
    FROM read_parquet(?) WHERE NOT external
    ORDER BY entity_id, prop, value, lang, original_value
"""


class Statement(NamedTuple):
    """One value of an entity's property, with what the crawler read it from."""

    value: str
    lang: str | None = None
    original: str | None = None


@dataclass
class Entity:
    """An entity as the crawler emitted it, before OpenSanctions merged any."""

    id: str
    schema: str
    props: dict[str, list[Statement]] = field(default_factory=dict)

    def values(self, prop: str) -> list[str]:
        return [s.value for s in self.props.get(prop, [])]

    def first(self, prop: str) -> str | None:
        return next(iter(self.values(prop)), None)


@dataclass
class Dataset:
    """One run of a crawler, with the QIDs OpenSanctions has matched to its IDs."""

    name: str
    url: str
    official: bool
    entities: dict[str, Entity]
    # Several for one ID if OpenSanctions merged Wikidata items, rightly or not.
    qids: dict[str, list[str]]

    def of(self, schema: str) -> list[Entity]:
        return [e for e in self.entities.values() if e.schema == schema]


def read_statements(path: Path) -> dict[str, Entity]:
    """Group the statements of a parquet file into entities."""
    entities: dict[str, Entity] = {}
    with duckdb.connect() as db:
        rows = db.execute(QUERY, [str(path)])
        while row := rows.fetchone():
            id, schema, prop, *statement = row
            entity = entities.setdefault(id, Entity(id, schema))
            entity.props.setdefault(prop, []).append(Statement(*statement))
    return entities


def read_qids(lines: Iterable[str]) -> dict[str, list[str]]:
    """Map every ID merged with a Wikidata item to the QIDs of its entity."""
    qids: dict[str, list[str]] = {}
    for line in lines:
        entity = json.loads(line)
        ids = {entity["id"], *entity["referents"]}
        if found := sorted(filter(is_qid, ids)):
            qids |= dict.fromkeys(ids, found)
    return qids


def fetch_dataset(http: Client, name: str) -> Dataset:
    """Download the last successful run of a dataset."""
    versions = http.get(f"{ARTIFACTS}/{name}/versions.json").raise_for_status().json()
    if not (version := versions.get("last_successful")):
        raise SystemExit(f"{name} has no successful run")
    base = f"{ARTIFACTS}/{name}/{version}"
    index: dict[str, Any] = http.get(f"{base}/index.json").raise_for_status().json()
    with TemporaryDirectory() as folder:

        def download(file: str) -> Path:
            path = Path(folder) / file
            with (
                http.stream("GET", f"{base}/{file}") as response,
                path.open("wb") as fh,
            ):
                response.raise_for_status()
                for chunk in response.iter_bytes():
                    fh.write(chunk)
            return path

        entities = read_statements(download("statements.parquet"))
        with download("entities.ftm.json").open(encoding="utf-8") as lines:
            qids = read_qids(lines)
    official = bool((index.get("publisher") or {}).get("official"))
    return Dataset(name, index["url"], official, entities, qids)


def held_by_person(dataset: Dataset) -> Iterator[list[tuple[Entity, list[Entity]]]]:
    """Yield the office-holders with their occupancies, those with one QID together."""
    terms: dict[str, list[Entity]] = defaultdict(list)
    for occupancy in dataset.of("Occupancy"):
        for holder in occupancy.values("holder"):
            terms[holder].append(occupancy)
    groups: dict[str, list[tuple[Entity, list[Entity]]]] = defaultdict(list)
    for person in dataset.of("Person"):
        if person.id in terms:
            key = dataset.qids.get(person.id, [person.id])[0]
            groups[key].append((person, terms[person.id]))
    yield from groups.values()
