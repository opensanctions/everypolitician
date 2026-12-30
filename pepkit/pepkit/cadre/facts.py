"""Attribute Wikidata facts to the statements that support them."""

from collections.abc import Iterable
from typing import Any

from cadet import CadreClient, RecordRef
from followthemoney import Schema
from followthemoney.types import registry
from httpx2 import Response
from rigour.langs import MULTI_LANG, PREFERRED_LANG, PREFERRED_LANGS

from pepkit.wikidata import Item, languages

# What cadre stores as the origin of facts from Wikidata, whichever job sent them. It is
# the name of a job that no longer exists: with another value, `write_record` would no
# longer retire the facts already stored under this one.
ORIGIN = "wd_person"
Facts = dict[str, list[dict[str, Any]]]


class FactBuilder:
    """Collect one record's facts, preferring direct citations over the item revision."""

    def __init__(self, schema: Schema, item: Item, origin: str = ORIGIN) -> None:
        self.origin = origin
        self.schema = schema
        self.revision = item.revision_url
        self._seen: dict[tuple[str, str, str | None], dict[str, Any]] = {}

    def _is_name(self, prop: str) -> bool:
        # FtM models individual name parts as strings.
        field = self.schema.properties[prop]
        return (
            field.type == registry.name or prop.endswith("Name") or prop == "nameSuffix"
        )

    @property
    def facts(self) -> Facts:
        """Choose tags after collecting all claims that can supply a spelling."""
        facts: Facts = {}
        for (prop, value, lang), fact in self._seen.items():
            if self._is_name(prop) and lang != PREFERRED_LANG:
                if (prop, value, PREFERRED_LANG) in self._seen:
                    continue
                if lang != MULTI_LANG and (prop, value, MULTI_LANG) in self._seen:
                    continue
            facts.setdefault(prop, []).append(fact)
        return facts

    def add(
        self,
        prop: str,
        raw: str,
        source_url: str | None = None,
        *,
        lang: str | None = None,
        rank: str = "web",
    ) -> None:
        field = self.schema.get(prop)
        assert field is not None, prop
        value = field.type.clean(raw, format=field.format)
        # Some cleaning peels one layer per pass, such as nested quotes. cadre cleans
        # again on write, so send the value it will store.
        while (
            value and (again := field.type.clean(value, format=field.format)) != value
        ):
            value = again
        if not value:
            return
        key = (prop, value, lang)
        if key in self._seen:
            existing = self._seen[key]
            if source_url and existing["source_url"] == self.revision:
                existing.update(source_url=source_url, original_value=raw)
            return
        self._seen[key] = {
            "value": value,
            "original_value": raw,
            "lang": lang,
            "source_url": source_url or self.revision,
            "rank": rank,
            "origin": self.origin,
        }

    def labels(
        self,
        prop: str,
        values: Iterable[tuple[str, str]],
        source_url: str | None = None,
    ) -> None:
        """Keep every spelling of a full name, and one translation of anything else."""
        field = self.schema.properties[prop]
        if field.type == registry.name:
            for lang, value in languages(values):
                self.add(prop, value, source_url, lang=lang)
            return

        # Sort the original tags so en wins over en-gb after normalization,
        # independently of the order in which the cache returned the labels.
        choices: dict[str, str] = {}
        for lang, value in languages(sorted(values)):
            if field.type.clean(value, format=field.format):
                choices.setdefault(lang, value)
        for lang in (PREFERRED_LANG, MULTI_LANG, *PREFERRED_LANGS, *choices):
            if lang in choices:
                self.add(prop, choices[lang], source_url, lang=lang)
                return


def _retire_stale(
    client: CadreClient,
    ref: RecordRef,
    author: int,
    managed: set[str],
    facts: Facts,
    stored: Facts,
    origin: str = ORIGIN,
) -> int:
    """Retire only this author's contributions from a fully refreshed record."""
    sent = {
        (prop, f["value"], f["lang"]) for prop, values in facts.items() for f in values
    }
    stale = [
        f["id"]
        for prop, values in stored.items()
        if prop in managed
        for f in values
        if f["author"] == author
        and f["origin"] == origin
        and f["namespace"] == ref.namespace
        and f["key"] == ref.key
        and f["rank"] != "deprecated"
        and (prop, f["value"], f["lang"]) not in sent
    ]
    if stale:
        client.post("facts/_delete", {"ids": stale})
    return len(stale)


def write_record(
    client: CadreClient,
    author: int,
    resource: str,
    ref: RecordRef,
    body: dict[str, Any],
    managed: set[str],
    origin: str = ORIGIN,
    *,
    folded: bool = False,
) -> tuple[Response, int]:
    """Refresh a record. Existing terms can share endpoints with another source."""
    facts = body["facts"]
    response = client.write(resource, ref, {"facts": facts} if folded else body)
    retired = _retire_stale(
        client, ref, author, managed, facts, response.json()["facts"], origin
    )
    return response, retired
