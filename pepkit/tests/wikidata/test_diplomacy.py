import pytest
from httpx2 import Client, MockTransport, Request, Response

from pepkit.cache import Cache
from pepkit.wikidata import SparqlClient
from pepkit.wikidata.diplomacy import (
    SENT_BY,
    SENT_TO,
    Accreditation,
    Diplomacy,
    load_diplomacy,
    receivers,
)
from tests.wikidata.factories import item, link

FR, IT, VA, MC, DE = "Q142", "Q38", "Q237", "Q235", "Q183"
DIPLOMACY = Diplomacy(
    sent_by={"Q1000": {FR}},
    sent_to={"Q1001": {IT}, "Q1002": {VA}},
    posts={"Q121998"},
    missions={
        "Q2000": Accreditation(frozenset({FR}), frozenset({IT})),
        "Q2001": Accreditation(frozenset({DE}), frozenset({IT})),
    },
)


@pytest.mark.parametrize(
    ("claims", "expected"),
    [
        ({"P279": ["Q1000", "Q1001"], "P17": [IT]}, ({FR}, {IT})),
        ({"P31": ["Q1000"], "P279": ["Q1002"], "P2389": ["Q2000"]}, ({FR}, {VA})),
        ({"P17": [IT], "P2389": ["Q2000"]}, ({FR}, {IT})),
        ({"P361": ["Q2000"]}, ({FR}, {IT})),
        ({"P279": ["Q1000"], "P2389": ["Q2001"]}, ({FR, DE}, {IT})),
        ({"P279": ["Q1001"], "P17": [IT]}, (set(), {IT})),
        ({"P279": ["Q121998"], "P17": [IT]}, (set(), set())),
        ({"P31": ["Q4164871"], "P17": [FR]}, None),
    ],
    ids=[
        "classes",
        "class-before-the-missions-receiver",
        "consul-by-the-mission-they-direct",
        "attache-by-the-mission-they-are-part-of",
        "class-and-mission-disagree-on-the-sender",
        "only-the-receiver-is-known",
        "diplomat-with-neither",
        "ordinary-office",
    ],
)
def test_a_diplomat_is_read_from_classes_and_missions_never_from_the_country(
    claims: dict[str, list[str]], expected: tuple[set[str], set[str]] | None
) -> None:
    office = item("Q1", **{p: [link(q) for q in v] for p, v in claims.items()})
    found = DIPLOMACY.of_office(office)
    sides = (set(found.senders), set(found.receivers)) if found else None
    assert sides == expected


@pytest.mark.parametrize(
    ("hosts", "jurisdictions", "heads", "kinds", "expected"),
    [
        ({IT}, set(), set(), (True, False), {IT}),
        ({IT}, {FR, IT}, set(), (True, False), {IT}),
        ({IT}, {VA}, set(), (True, False), set()),
        ({IT}, {VA}, {VA}, (True, False), {VA}),
        ({DE}, {MC}, {DE, MC}, (True, False), {DE}),
        ({DE}, set(), {IT, MC}, (True, False), set()),
        ({DE}, {"Q980"}, set(), (False, True), {DE}),
        ({IT}, set(), set(), (False, False), set()),
    ],
    ids=[
        "host",
        "host-among-jurisdictions",
        "accredited-elsewhere",
        "ambassador-before-host",
        "ambassadors-to-several-and-the-host",
        "ambassadors-to-several-but-not-the-host",
        "consular-district",
        "mission-to-an-organisation",
    ],
)
def test_a_mission_is_accredited_where_its_ambassador_is_else_to_its_host(
    hosts: set[str],
    jurisdictions: set[str],
    heads: set[str],
    kinds: tuple[bool, bool],
    expected: set[str],
) -> None:
    assert receivers({FR}, hosts, jurisdictions, heads, kinds) == expected


def test_missions_are_loaded_with_the_country_of_the_ministry_that_runs_them() -> None:
    answers = {
        f"wd:{SENT_BY} ;": ("Q1000", FR),
        f"wd:{SENT_TO} ; wdt:P17 ?value }}": ("Q1001", IT),
        "?key wdt:P31 ?value": ("Q2000", "Q3917681"),
        "?key wdt:P137 ?value": ("Q2000", "Q3000"),
        ". ?key wdt:P17 ?value }": ("Q2000", IT),
        "?population": ("Q3000", FR),
        "wdt:P279* wd:Q3917681 .": ("Q3917681", "Q3917681"),
        "wdt:P279* wd:Q1251687 .": ("Q121998", "Q1251687"),
    }

    def serve(request: Request) -> Response:
        query = request.url.params["query"]
        found = [pair for part, pair in answers.items() if part in query]
        entity = "http://www.wikidata.org/entity/"
        rows = [
            {
                name: {"type": "uri", "value": entity + qid}
                for name, qid in zip(("key", "value"), pair, strict=True)
            }
            for pair in found
        ]
        return Response(200, json={"results": {"bindings": rows}})

    with Cache("sqlite://") as cache, Client(transport=MockTransport(serve)) as http:
        service = SparqlClient(cache, http, "https://sparql.test/")
        cache.wait = lambda *_: None  # type: ignore[method-assign]
        found = load_diplomacy(service)
    assert (found.sent_by, found.sent_to) == ({"Q1000": {FR}}, {"Q1001": {IT}})
    assert found.posts == {"Q121998"}
    assert found.missions == {
        "Q2000": Accreditation(frozenset({FR}), frozenset({IT})),
    }
