"""Import one human by Wikidata QID and refresh this job's biographical facts.

Run python -m jobs.wd_person Q7747 with a data-viewer and data-editor token.
Pass --refresh to reread the person, name parts and places from Wikidata.
"""

import argparse
import logging
import os
from collections.abc import Iterable
from typing import Any

from cadet import CadreClient, NotFound, RecordRef
from followthemoney import model
from followthemoney.types import registry
from httpx2 import Client
from pepkit import Cache
from pepkit.wikidata import Item, WikidataClient
from rigour.territories import get_territory_by_qid

from jobs.wd_person.place import birthplace

log = logging.getLogger("jobs.wd_person")
ORIGIN = "wd_person"
GENDERS = {"Q6581097": "male", "Q6581072": "female"}
LINKS = {"P735": "firstName", "P734": "lastName", "P19": "birthPlace"}
MANAGED = {
    "wikidataId",
    "name",
    "alias",
    "birthDate",
    "deathDate",
    "gender",
    "citizenship",
    "birthCountry",
    *LINKS.values(),
}
Facts = dict[str, list[dict[str, Any]]]


def person_facts(wd: WikidataClient, item: Item) -> Facts:
    """Collect a complete source snapshot before any changes reach cadre."""
    if not any(c.qid == "Q5" and c.rank != "deprecated" for c in item.claims("P31")):
        return {}

    person = model.get("Person")
    assert person is not None
    facts: Facts = {}
    seen: set[tuple[str, str, str | None]] = set()
    source = f"https://www.wikidata.org/wiki/{item.qid}?oldid={item.data['lastrevid']}"

    def add(prop: str, raw: str, lang: str | None = None, rank: str = "web") -> None:
        field = person.get(prop)
        assert field is not None
        value = field.type.clean(raw, format=field.format)
        if not value or (prop, value, lang) in seen:
            return
        seen.add((prop, value, lang))
        facts.setdefault(prop, []).append(
            {
                "value": value,
                "original_value": raw,
                "lang": lang,
                "source_url": source,
                "rank": rank,
                "origin": ORIGIN,
            }
        )

    def labels(prop: str, values: Iterable[tuple[str, str]]) -> None:
        for language, value in values:
            if (lang := registry.language.clean(language)) is not None:
                add(prop, value, lang)

    labels("name", item.labels)
    labels("alias", item.aliases)
    if not facts:
        return {}

    add("wikidataId", item.qid)
    if item.requested != item.qid:
        add("wikidataId", item.requested, rank="deprecated")
    for prop, field in (("P569", "birthDate"), ("P570", "deathDate")):
        for claim in item.best(prop):
            if (value := claim.time) is not None:
                add(field, value)
    for key in item.qids("P21"):
        if key in GENDERS:
            add("gender", GENDERS[key])
    for key in item.qids("P27"):
        country = get_territory_by_qid(key)
        if country:
            add("citizenship", country.code)
        else:
            log.warning("Unknown citizenship %s for %s", key, item.qid)

    dates = facts.get("birthDate", [])
    birth = dates[0]["value"] if len(dates) == 1 else None
    linked = wd.fetch_items(key for prop in LINKS for key in item.qids(prop))
    for prop, field in LINKS.items():
        for key in item.qids(prop):
            if key not in linked:
                raise RuntimeError(f"Missing linked {prop} item {key}")
            if field == "birthPlace":
                place = birthplace(wd, linked[key], birth)
                labels(field, place.labels.items())
                if place.country:
                    add("birthCountry", place.country)
            else:
                labels(field, linked[key].labels)
    return facts


def publish(client: CadreClient, item: Item, facts: Facts) -> int:
    """Refresh this job's contribution while preserving facts from other sources."""
    ref = client.ref("wikidata", item.qid)
    also: list[RecordRef] = []
    if item.requested != item.qid:
        old = client.ref("wikidata", item.requested)
        ids = set()
        for key in (old, ref):
            try:
                ids.add(client.get_person(key).id)
            except NotFound:
                pass
        if len(ids) > 1:
            raise RuntimeError(
                f"Redirect would merge different people: {item.requested}, {item.qid}"
            )
        also.append(old)
    author = client.get("me").json()["id"]
    response = client.write("persons", ref, {"facts": facts, "same_as": also})
    person = response.json()
    sent = {
        (prop, f["value"], f["lang"]) for prop, values in facts.items() for f in values
    }
    stale = [
        f["id"]
        for prop, values in person["facts"].items()
        if prop in MANAGED
        for f in values
        if f["author"] == author
        and f["origin"] == ORIGIN
        and f["namespace"] == ref.namespace
        and f["key"] == ref.key
        and f["rank"] != "deprecated"
        and (prop, f["value"], f["lang"]) not in sent
    ]
    if stale:
        client.post("facts/_delete", {"ids": stale})
    log.info(
        "%s person %s (%s), %d facts sent, %d retired",
        "Created" if response.status_code == 201 else "Updated",
        person["id"],
        item.qid,
        len(sent),
        len(stale),
    )
    return int(person["id"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("qid")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    if not os.environ.get("CADRE_API_TOKEN"):
        raise SystemExit("CADRE_API_TOKEN is not set")
    with Cache() as cache, Client(timeout=60) as http:
        wd = WikidataClient(cache, http, refresh=args.refresh)
        item = wd.fetch_item(args.qid)
        if item is None or not (facts := person_facts(wd, item)):
            log.info("Skipped %s, no named human found", args.qid)
            return
    with CadreClient() as client:
        publish(client, item, facts)
