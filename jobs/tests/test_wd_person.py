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


def cited(statement: Row, *urls: str) -> Row:
    references = [{"snaks": {"P854": [{"datavalue": {"value": url}}]}} for url in urls]
    return {**statement, "references": references}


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
    register = "https://example.org/register"
    profile = "http://example.org/profile"
    person = entity(
        "Q100",
        "Alex Smith",
        P31=[link("Q5")],
        P735=[cited(link("Q101"), profile)],
        P734=[link("Q102")],
        P19=[cited(link("Q103", "preferred"), register), link("Q104")],
        P569=[when("1952-10-00", 10), cited(when("1952-10-00", 10), register, profile)],
        P570=[cited(when("2022-00-00", 9), "invalid")],
        P21=[cited(link("Q6581072"), profile), link("Q999999")],
        P27=[
            cited(link("Q159"), profile),
            cited(link("Q159"), register),
            link("Q183"),
            link("Q30", "deprecated"),
        ],
    )
    person["labels"].update(mul=label("Alex Smith", "mul"), zz=label("Unknown", "zz"))
    person["aliases"]["en"] = [label("A. Smith"), label("A. Smith")]
    person["aliases"]["ru"] = [label("А. Смит", "ru")]
    first = entity("Q101", "Alex")
    first["labels"]["ru"] = label("Алекс", "ru")
    hospital = entity("Q103", "Hospital", P131=[link("Q104")], P17=[link("Q159")])
    hospital["labels"].update(
        ru=label("Больница", "ru"),
        mul=label("Hospital", "mul"),
        **{"en-gb": label("City Hospital", "en-gb")},
    )
    end = when("1991-12-25")
    city = entity(
        "Q104",
        "Saint Petersburg",
        P17=[
            link("Q159", "preferred", P580=end),
            link("Q15180", P580=when("0895-00-00", 9), P582=end),
        ],
        P1448=[claim({"language": "ru", "text": "Ленинград"}, P582=end)],
        P1705=[claim({"language": "ru", "text": "Санкт-Петербург"})],
    )
    with Cache("sqlite://") as cache, Client() as http:
        cache.put_items(
            {
                "Q101": first,
                "Q102": entity("Q102", "Smith"),
                "Q103": hospital,
                "Q104": city,
            }
        )
        wd = WikidataClient(cache, http)
        facts = person_facts(wd, Item("Q99", person))
        assert {
            k: [(f["value"], f["lang"]) for f in values] for k, values in facts.items()
        } == {
            "name": [("Alex Smith", "eng"), ("Alex Smith", "mul")],
            "alias": [("A. Smith", "eng"), ("А. Смит", "rus")],
            "wikidataId": [("Q100", None), ("Q99", None)],
            "firstName": [("Alex", "eng"), ("Алекс", "rus")],
            "lastName": [("Smith", "eng")],
            "birthDate": [("1952-10", None)],
            "deathDate": [("2022", None)],
            "birthPlace": [("Hospital, Leningrad", "eng")],
            "birthCountry": [("suhh", None)],
            "citizenship": [("ru", None), ("de", None)],
            "gender": [("female", None)],
        }
        assert facts["wikidataId"][1]["rank"] == "deprecated"
        revision = "https://www.wikidata.org/wiki/Q100?oldid=1234"
        for prop in ("name", "alias", "wikidataId", "lastName", "deathDate"):
            assert all(f["source_url"] == revision for f in facts[prop])
        for prop in ("birthPlace", "birthCountry", "birthDate"):
            assert facts[prop][0]["source_url"] == register
        for prop in ("firstName", "gender", "citizenship"):
            assert facts[prop][0]["source_url"] == profile
        assert facts["citizenship"][1]["source_url"] == revision
        assert not person_facts(wd, Item("Q104", city))

        # Two equally ranked places still represent two claims.
        person["claims"]["P19"][1]["rank"] = "preferred"
        places = person_facts(wd, Item("Q100", person))["birthPlace"]
        assert [(f["value"], f["lang"]) for f in places] == [
            ("Hospital, Leningrad", "eng"),
            ("Leningrad", "eng"),
        ]

        cache.put_items({"Q233": entity("Q233", "Malta")})
        person["claims"]["P19"] = [cited(link("Q233"), register)]
        facts = person_facts(wd, Item("Q100", person))
        assert "birthPlace" not in facts
        assert facts["birthCountry"][0]["value"] == "mt"
        assert facts["birthCountry"][0]["source_url"] == register


def test_refresh_by_record_and_author() -> None:
    item = Item(
        "Q99", entity("Q100", "Alex Smith", P31=[link("Q5")], P19=[link("Q101")])
    )
    with Cache("sqlite://") as cache, Client() as http:
        place = entity("Q101", "Rabat")
        place["labels"]["mt"] = label("Rabat", "mt")
        cache.put_items({"Q101": place})
        facts = person_facts(WikidataClient(cache, http), item)
    old = dict(id=1, author=5, key="Q100", namespace="wikidata", **facts["name"][0])
    rows = [
        old,
        {**old, "id": 2, "author": 6},
        {**old, "id": 3, "key": "Q99"},
        {**old, "id": 4, "origin": "other"},
    ]
    birthplace = {**old, **facts["birthPlace"][0], "id": 5}
    places = [
        birthplace,
        {**birthplace, "id": 6, "lang": "mlt"},
        {**birthplace, "id": 7, "lang": "mlt", "author": 6},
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
        stored = {
            "name": rows,
            "birthPlace": [f for f in places if f["id"] not in deleted],
        }
        return Response(
            201 if len(writes) == 1 else 200, json={"id": 12, "facts": stored}
        )

    with CadreClient(transport=MockTransport(serve)) as client:
        assert publish(client, item, facts) == 12
        assert deleted == [6]
        publish(client, item, facts)
        assert writes[0] == writes[1] and deleted == [6]
        assert writes[0]["facts"]["name"][0]["origin"] == ORIGIN
        facts["name"][0]["value"] = "Alex Jones"
        publish(client, item, facts)
        assert deleted == [6, 1]
