import json
from typing import Any

from cadet import CadreClient
from httpx2 import Client, MockTransport, Request, Response
from pepkit import Cache
from pepkit.wikidata import Item, WikidataClient

from jobs.wd_person import ORIGIN, person_facts, publish

Row = dict[str, Any]


def label(value: str, language: str = "en") -> Row:
    return {"value": value, "language": language}


def claim(value: Row, rank: str = "normal", **limits: Row) -> Row:
    return {
        "mainsnak": {"datavalue": {"value": value}},
        "rank": rank,
        "qualifiers": {prop: [row["mainsnak"]] for prop, row in limits.items()},
    }


def link(qid: str, rank: str = "normal", **limits: Row) -> Row:
    return claim({"id": qid}, rank, **limits)


def when(day: str, precision: int = 11) -> Row:
    return claim(
        {
            "time": f"+{day}T00:00:00Z",
            "precision": precision,
            "calendarmodel": "http://www.wikidata.org/entity/Q1985727",
        }
    )


def entity(qid: str, name: str, **claims: list[Row]) -> Row:
    return {
        "id": qid,
        "lastrevid": 1234,
        "labels": {"en": label(name)},
        "aliases": {},
        "claims": claims,
        "descriptions": {},
        "sitelinks": {},
    }


def test_biography() -> None:
    person = entity(
        "Q100",
        "Alex Smith",
        P31=[link("Q5")],
        P735=[link("Q101")],
        P734=[link("Q102")],
        P19=[link("Q103", "preferred"), link("Q104")],
        P569=[when("1952-10-00", 10)],
        P570=[when("2022-00-00", 9)],
        P21=[link("Q6581072"), link("Q999999")],
        P27=[link("Q159"), link("Q183"), link("Q30", "deprecated")],
    )
    person["labels"].update(mul=label("Alex Smith", "mul"), zz=label("Unknown", "zz"))
    person["aliases"]["en"] = [label("A. Smith"), label("A. Smith")]
    end = when("1991-12-25")
    city = entity(
        "Q104",
        "Saint Petersburg",
        P17=[link("Q159", "preferred", P580=end), link("Q15180", P582=end)],
        P1448=[claim({"language": "ru", "text": "Ленинград"}, P582=end)],
        P1705=[claim({"language": "ru", "text": "Санкт-Петербург"})],
    )
    with Cache("sqlite://") as cache, Client() as http:
        cache.put_items(
            {
                "Q101": entity("Q101", "Alex"),
                "Q102": entity("Q102", "Smith"),
                "Q103": entity(
                    "Q103", "Hospital", P131=[link("Q104")], P17=[link("Q159")]
                ),
                "Q104": city,
            }
        )
        wd = WikidataClient(cache, http)
        facts = person_facts(wd, Item("Q99", person))
        assert {
            k: [(f["value"], f["lang"]) for f in values] for k, values in facts.items()
        } == {
            "name": [("Alex Smith", "eng"), ("Alex Smith", "mul")],
            "alias": [("A. Smith", "eng")],
            "wikidataId": [("Q100", None), ("Q99", None)],
            "firstName": [("Alex", "eng")],
            "lastName": [("Smith", "eng")],
            "birthDate": [("1952-10", None)],
            "deathDate": [("2022", None)],
            "birthPlace": [("Hospital, Leningrad, SU", "eng")],
            "birthCountry": [("suhh", None)],
            "citizenship": [("ru", None), ("de", None)],
            "gender": [("female", None)],
        }
        assert facts["wikidataId"][1]["rank"] == "deprecated"
        assert facts["name"][0]["source_url"].endswith("Q100?oldid=1234")
        assert not person_facts(wd, Item("Q104", city))


def test_refresh_by_record_and_author() -> None:
    item = Item("Q99", entity("Q100", "Alex Smith", P31=[link("Q5")]))
    with Cache("sqlite://") as cache, Client() as http:
        facts = person_facts(WikidataClient(cache, http), item)
    old = dict(id=1, author=5, key="Q100", namespace="wikidata", **facts["name"][0])
    rows = [
        old,
        {**old, "id": 2, "author": 6},
        {**old, "id": 3, "key": "Q99"},
        {**old, "id": 4, "origin": "other"},
    ]
    deleted: list[int] = []
    writes: list[Row] = []

    def serve(request: Request) -> Response:
        path = request.url.path
        if path.endswith("/me"):
            return Response(200, json={"id": 5})
        if request.method == "GET":
            return Response(404, json={"detail": "Unknown QID"})
        body = json.loads(request.content)
        if path.endswith("facts/_delete"):
            deleted.extend(body["ids"])
            return Response(204)
        assert path.endswith("/persons/r/wikidata/Q100")
        assert body["same_as"] == [{"namespace": "wikidata", "key": "Q99"}]
        writes.append(body)
        return Response(
            201 if len(writes) == 1 else 200, json={"id": 12, "facts": {"name": rows}}
        )

    with CadreClient(transport=MockTransport(serve)) as client:
        assert publish(client, item, facts) == 12
        publish(client, item, facts)
        assert writes[0] == writes[1] and not deleted
        assert writes[0]["facts"]["name"][0]["origin"] == ORIGIN
        facts["name"][0]["value"] = "Alex Jones"
        publish(client, item, facts)
        assert deleted == [1]
