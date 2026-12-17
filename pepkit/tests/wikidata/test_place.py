from collections.abc import Iterator
from typing import Any

import pytest
from httpx2 import Client, MockTransport, Request, Response

from pepkit import Cache
from pepkit.wikidata import Item, MissingLink, WikidataClient
from pepkit.wikidata.place import birthplace

Row = dict[str, Any]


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
        "lastrevid": 1,
        "labels": {"en": {"language": "en", "value": name}},
        "aliases": {},
        "claims": claims,
        "descriptions": {},
        "sitelinks": {},
    }


END = when("1991-12-25")
HOSPITAL = entity("Q103", "Hospital", P131=[link("Q104")], P17=[link("Q159")])
CITY = entity(
    "Q104",
    "Saint Petersburg",
    P17=[
        link("Q159", "preferred", P580=END),
        link("Q15180", P580=when("0895-00-00", 9), P582=END),
    ],
    P1448=[claim({"language": "ru", "text": "Ленинград"}, P582=END)],
    P1705=[claim({"language": "ru", "text": "Санкт-Петербург"})],
)


@pytest.fixture
def wd() -> Iterator[WikidataClient]:
    def missing(request: Request) -> Response:
        return Response(200, json={"entities": {"Q106": {"missing": ""}}})

    with Cache("sqlite://") as cache, Client(transport=MockTransport(missing)) as http:
        cache.put_items({"Q104": CITY})
        yield WikidataClient(cache, http)


@pytest.mark.parametrize(
    "birth, labels, country",
    [
        ("1952-10", {"en": "Hospital, Leningrad"}, "suhh"),
        ("1952", {"en": "Hospital, Leningrad"}, "suhh"),
        ("1995-03-01", {"en": "Hospital, Saint Petersburg"}, "ru"),
        (None, {"en": "Hospital, Saint Petersburg"}, None),
    ],
    ids=["soviet month", "soviet year", "after the union", "unknown birth"],
)
def test_birthplace_uses_the_geography_at_birth(
    wd: WikidataClient, birth: str | None, labels: dict[str, str], country: str | None
) -> None:
    place = birthplace(wd, Item("Q103", HOSPITAL), birth)
    assert place.labels == labels
    assert place.country == country


def test_country_birthplace_has_only_a_country(wd: WikidataClient) -> None:
    place = birthplace(wd, Item("Q233", entity("Q233", "Malta")), "1970")
    assert place.labels == {}
    assert place.country == "mt"


def test_missing_parent_is_a_missing_link(wd: WikidataClient) -> None:
    orphan = entity("Q105", "Clinic", P131=[link("Q106")])
    with pytest.raises(MissingLink):
        birthplace(wd, Item("Q105", orphan), "1970")
