from httpx2 import Client

from pepkit import Cache
from pepkit.cadre.person import person_facts
from pepkit.wikidata import Item, WikidataClient
from tests.cadre.factories import cited, claim, entity, label, link, when


def test_biography() -> None:
    register = "https://example.org/register"
    profile = "http://example.org/profile"
    person = entity(
        "Q100",
        "Alex Smith",
        P31=[link("Q5")],
        P735=[
            cited(link("Q101", P1545=claim("2")), profile),
            link("Q105", P1545=claim("3")),
            link("Q108", "deprecated", P1545=claim("1")),
        ],
        P734=[link("Q102")],
        P1950=[link("Q106")],
        P5056=[link("Q107")],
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
    person["descriptions"] = {
        "de": label("Politikerin", "de"),
        "en": label("politician"),
        "mul": label("politica", "mul"),
    }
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
                "Q105": entity("Q105", "Robin"),
                "Q106": entity("Q106", "Jones"),
                "Q107": entity("Q107", "Ivanovna"),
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
            "notes": [("politician", "eng")],
            "wikidataId": [("Q100", None), ("Q99", None)],
            "firstName": [("Alex", "eng")],
            "middleName": [("Robin", "eng")],
            "lastName": [("Smith", "eng"), ("Jones", "eng")],
            "fatherName": [("Ivanovna", "eng")],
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
