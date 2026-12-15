import json
from typing import Any

import pytest
from cadet import CadreClient
from followthemoney import model
from httpx2 import Client, MockTransport, Request, Response
from pepkit import Cache
from pepkit.wikidata import Item, WikidataClient

from jobs.wd_person import ORIGIN, person_facts, publish
from jobs.wd_person.positions import collect
from jobs.wikidata.facts import FactBuilder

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
    person["labels"].update(
        mul=label("Alex Smith", "mul"),
        de=label("Alex Smith", "de"),
        ru=label("Алекс Смит", "ru"),
        zz=label("Unknown", "zz"),
    )
    person["aliases"]["en"] = [label("A. Smith"), label("A. Smith")]
    person["aliases"]["ru"] = [label("А. Смит", "ru"), label("Алекс Смит", "ru")]
    person["aliases"]["mul"] = [label("Алекс Смит", "mul")]
    first = entity("Q101", "Alex")
    first["labels"].update(fr=label("Alex", "fr"), ru=label("Алекс", "ru"))
    last = entity("Q102", "Smith")
    last["labels"].update(de=label("Smith", "de"), fr=label("Smith", "fr"))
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
                "Q102": last,
                "Q103": hospital,
                "Q104": city,
            }
        )
        wd = WikidataClient(cache, http)
        facts = person_facts(wd, Item("Q99", person))
        assert {
            k: [(f["value"], f["lang"]) for f in values] for k, values in facts.items()
        } == {
            "name": [("Alex Smith", "eng"), ("Алекс Смит", "rus")],
            "alias": [("A. Smith", "eng"), ("А. Смит", "rus"), ("Алекс Смит", "mul")],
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

        # Separate claims can supply the same name part in either order.
        claims = [
            ([("fr", "Jean"), ("de", "Jean"), ("mul", "Lee")], register),
            ([("en", " Lee "), ("fr", "Lee")], profile),
        ]
        for order in (claims, claims[::-1]):
            builder = FactBuilder(model["Person"], Item("Q100", person))
            for labels, source in order:
                builder.labels("middleName", labels, source)
            parts = builder.facts["middleName"]
            assert {(f["value"], f["lang"]) for f in parts} == {
                ("Jean", "fra"),
                ("Jean", "deu"),
                ("Lee", "eng"),
            }
            winner = next(f for f in parts if f["lang"] == "eng")
            assert (
                winner["source_url"] == profile and winner["original_value"] == " Lee "
            )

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
        {**old, "id": 8, "lang": "mul"},
        {**old, "id": 9, "lang": "fra", "author": 6},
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
            "name": [f for f in rows if f["id"] not in deleted],
            "birthPlace": [f for f in places if f["id"] not in deleted],
        }
        return Response(
            201 if len(writes) == 1 else 200, json={"id": 12, "facts": stored}
        )

    with CadreClient(transport=MockTransport(serve)) as client:
        assert publish(client, item, facts) == 12
        assert deleted == [8, 6]
        publish(client, item, facts)
        assert writes[0] == writes[1] and deleted == [8, 6]
        assert writes[0]["facts"]["name"][0]["origin"] == ORIGIN
        facts["name"][0]["value"] = "Alex Jones"
        publish(client, item, facts)
        assert deleted == [8, 6, 1]


def term(key: str, qid: str, rank: str = "normal", **qualifiers: Row) -> Row:
    return {"id": f"Q100${key}", **link(qid, rank, **qualifiers)}


def test_offices(caplog: pytest.LogCaptureFixture) -> None:
    roster = "https://example.org/roster"
    charter = "https://example.org/charter"
    first = term(
        "first",
        "Q201",
        P580=when("1998-06-00", 10),
        P582=when("2002-05-04"),
        P768=link("Q300"),
        P4100=link("Q301"),
    )
    first["id"] = "q100$First-aB"
    person = entity(
        "Q100",
        "Alex Smith",
        P31=[link("Q5")],
        P39=[
            cited(first, roster, charter),
            term("second", "Q200", "preferred", P585=when("2010-00-00", 9)),
            cited(term("national", "Q202"), roster),
            term("known", "Q203"),
            term("generic", "Q30185", P1001=link("Q400")),
            term("missing", "Q204"),
            term("ambiguous", "Q205"),
            term("conflict", "Q206"),
            term("removed", "Q207", "deprecated"),
            link("Q208"),
        ],
    )
    mayor = entity(
        "Q200",
        "Mayor of Example",
        P279=[link("Q30185")],
        P1001=[link("Q400")],
        P17=[link("Q401")],
        P571=[cited(when("1900-00-00", 9), charter)],
        P576=[when("2012-01-01")],
        P1342=[claim({"amount": "+2"}), claim({"amount": "+1"}, "preferred")],
    )
    mayor["aliases"]["en"] = [label("Example mayor")]
    mayor["descriptions"]["en"] = label(" ")
    mayor["descriptions"]["de"] = label("Bürgermeister der Stadt", "de")
    mayor["descriptions"]["fr"] = label("maire de la ville", "fr")
    district = entity("Q300", "South")
    district["labels"]["fr"] = label("Sud", "fr")
    group = entity("Q301", "")
    group["labels"] = {
        "fr": label("Groupe bleu", "fr"),
        "mul": label("Blue group", "mul"),
    }
    items = {
        "Q200": mayor,
        "Q201": mayor,
        "Q202": entity("Q202", "Minister of Finance", P17=[link("Q401")]),
        "Q203": entity("Q203", "Existing office"),
        "Q204": entity(
            "Q204", "Local office", P1001=[link("Q404")], P17=[link("Q401")]
        ),
        "Q205": entity("Q205", "Ambiguous", P1001=[link("Q400"), link("Q401")]),
        "Q206": entity("Q209", "Merged on Wikidata"),
        "Q300": district,
        "Q301": group,
    }

    def wikidata(request: Request) -> Response:
        keys = request.url.params["ids"].split("|")
        assert keys == sorted(items)
        return Response(200, json={"entities": items})

    def cadre(request: Request) -> Response:
        assert request.method == "GET"
        path = request.url.path
        key = path.split("/")[-1]
        now = "2026-01-01T00:00:00Z"
        row: Row = {
            "id": int(key[1:]),
            "label": key,
            "records": [],
            "facts": {},
            "status": "active",
            "created_at": now,
            "updated_at": now,
            "changed_at": now,
        }
        if "/territories/" in path and key in ("Q400", "Q401"):
            row.update(
                level="municipal" if key == "Q400" else "national",
                code=None,
                parent_id=None,
                population=None,
                is_country=key == "Q401",
            )
        elif "/positions/" in path and key in ("Q203", "Q206", "Q209"):
            row.update(
                territory_id=401,
                position_type_code="legislature.member",
                expected_size=10,
                body_id=1,
            )
        else:
            return Response(404, json={"detail": "Unknown QID"})
        return Response(200, json=row)

    with (
        Cache("sqlite://") as cache,
        Client(transport=MockTransport(wikidata)) as http,
        CadreClient(transport=MockTransport(cadre)) as client,
    ):
        wd = WikidataClient(cache, http)
        result = collect(client, wd, Item("Q99", person))
        assert set(result.positions) == {"Q200", "Q202", "Q203"}
        assert result.existing_ids == {"Q203": 203}
        assert set(result.positions["Q203"]) == {"same_as", "facts"}
        assert result.positions["Q202"]["territory"] == client.ref("wikidata", "Q401")
        position = result.positions["Q200"]
        assert position["territory"] == client.ref("wikidata", "Q400")
        assert position["same_as"] == [client.ref("wikidata", "Q201")]
        facts = position["facts"]
        assert {k: [f["value"] for f in v] for k, v in facts.items()} == {
            "name": ["Mayor of Example"],
            "alias": ["Example mayor"],
            "description": ["maire de la ville"],
            "wikidataId": ["Q200", "Q201"],
            "inceptionDate": ["1900"],
            "dissolutionDate": ["2012-01-01"],
            "numberOfSeats": ["1"],
        }
        assert facts["description"][0]["lang"] == "fra"
        assert facts["wikidataId"][1]["rank"] == "deprecated"
        assert facts["inceptionDate"][0]["source_url"] == charter
        assert facts["name"][0]["source_url"].endswith("Q200?oldid=1234")

        assert set(result.tenures) == {
            "Q100-First-aB",
            "Q100-second",
            "Q100-national",
            "Q100-known",
        }
        for key in ("Q100-First-aB", "Q100-second"):
            assert result.tenures[key]["person"] == client.ref("wikidata", "Q100")
            assert result.tenures[key]["position"] == client.ref("wikidata", "Q200")
        dates = result.tenures["Q100-First-aB"]["facts"]
        assert {k: [f["value"] for f in v] for k, v in dates.items()} == {
            "startDate": ["1998-06"],
            "endDate": ["2002-05-04"],
            "constituency": ["South"],
            "politicalGroup": ["Blue group"],
        }
        assert dates["politicalGroup"][0]["lang"] == "mul"
        assert all(f["source_url"] == roster for v in dates.values() for f in v)
        assert result.tenures["Q100-second"]["facts"]["date"][0]["value"] == "2010"
        assert (
            result.tenures["Q100-national"]["facts"]["sourceUrl"][0]["value"] == roster
        )
        fallback = result.tenures["Q100-known"]["facts"]["sourceUrl"][0]
        assert (
            fallback["source_url"]
            == fallback["value"]
            == Item("Q100", person).revision_url
        )
        assert result.skipped_statements == 5
        assert result.skipped_positions == {"Q30185", "Q204", "Q205", "Q209"}
        assert "Q100$missing (Q204): unresolved P1001 territory Q404" in caplog.text
        assert "conflicting P1001 territories" in caplog.text
        assert "redirect would merge" in caplog.text


def test_refresh_tenures(caplog: pytest.LogCaptureFixture) -> None:
    now = "2026-01-01T00:00:00Z"
    timestamps = {"created_at": now, "updated_at": now}
    common: Row = {**timestamps, "changed_at": now, "records": []}
    person = {"namespace": "wikidata", "key": "Q100"}
    position = {"namespace": "wikidata", "key": "Q200"}
    stored: Row = {
        **common,
        "id": 33,
        "person": person,
        "position": position,
        "person_id": 11,
        "position_id": 22,
        "status": "unknown",
        "start_date": "2021",
        "end_date": None,
        "term_start": None,
        "term_end": None,
        "declaration_date": None,
        "ended_on": None,
        "records": [
            {**timestamps, "namespace": "wikidata-p39", "key": key}
            for key in ("Q100-term", "Q100-gone", "Q100-deprecated", "Q999-other")
        ],
    }
    writes: list[tuple[str, Row]] = []
    deleted: list[int] = []
    old: Row = {
        "id": 1,
        "key": "Q100-term",
        "namespace": "wikidata-p39",
        "author": 5,
        "origin": ORIGIN,
        "rank": "web",
        "value": "2021",
        "lang": None,
        "source_url": "https://example.org/old",
    }

    def serve(request: Request) -> Response:
        path = request.url.path.split("/api/1/")[-1]
        if request.method == "GET":
            if path == "me":
                return Response(200, json={"id": 5})
            if path == "persons/r/wikidata/Q100":
                return Response(
                    200,
                    json={
                        **common,
                        "id": 11,
                        "label": "Alex Smith",
                        "status": "active",
                        "birth_date": None,
                        "death_date": None,
                        "country_ids": [],
                        "facts": {},
                    },
                )
            if path == "positions/r/wikidata/Q200":
                return Response(
                    200,
                    json={
                        **common,
                        "id": 22,
                        "label": "Minister",
                        "status": "active",
                        "territory_id": 123,
                        "position_type_code": None,
                        "body_id": None,
                        "expected_size": None,
                        "facts": {},
                    },
                )
            if path == "tenures":
                assert request.url.params["person"] == "11"
                return Response(200, json={"results": [stored], "total": 1})
            assert path == "tenures/r/wikidata-p39/Q100-new"
            return Response(404, json={"detail": "Missing tenure"})

        body = json.loads(request.content)
        if path == "facts/_delete":
            deleted.extend(body["ids"])
            return Response(204)
        writes.append((path, body))
        if path == "tenures/r/wikidata-p39/Q100-term":
            rows = [
                old.copy(),
                {**old, "id": 2, "author": 6},
                {**old, "id": 3, "key": "Q100-gone"},
            ]
            return Response(200, json={"id": 33, "facts": {"startDate": rows}})
        return Response(201, json={"id": 11, "facts": {}})

    new_url = "https://example.org/correction"
    corrected = cited(term("term", "Q200", P580=when("2021-08-01")), new_url)
    item = Item(
        "Q100",
        entity(
            "Q100",
            "Alex Smith",
            P31=[link("Q5")],
            P39=[
                corrected,
                term("new", "Q200"),
                term("deprecated", "Q200", "deprecated"),
            ],
        ),
    )
    with (
        Cache("sqlite://") as cache,
        Client() as http,
        CadreClient(transport=MockTransport(serve)) as client,
    ):
        cache.put_items({"Q200": entity("Q200", "Minister")})
        wd = WikidataClient(cache, http)
        facts = person_facts(wd, item)
        offices = collect(client, wd, item)
        publish(client, item, facts, offices)
        assert [path for path, _ in writes] == [
            "persons/r/wikidata/Q100",
            "positions/r/wikidata/Q200",
            "tenures/r/wikidata-p39/Q100-term",
            "tenures/r/wikidata-p39/Q100-new",
        ]
        assert set(writes[2][1]) == {"facts"}
        start = writes[2][1]["facts"]["startDate"][0]
        assert start["value"] == "2021-08-01" and start["source_url"] == new_url
        assert writes[3][1]["person"] == person and writes[3][1]["position"] == position
        assert deleted == [1]
        assert "Q100-gone" in caplog.text and "Q100-deprecated" in caplog.text
        assert "Q999-other" not in caplog.text

        old.update(id=4, value="2021-08-01")
        publish(client, item, facts, offices)
        assert writes[:4] == writes[4:] and deleted == [1]

        writes.clear()
        stored["position_id"] = 99
        with pytest.raises(RuntimeError, match="would reassign tenure"):
            publish(client, item, facts, offices)
        assert not writes
