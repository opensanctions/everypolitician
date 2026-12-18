"""A country's Wikidata positions enter cadre untyped, in the organisation they sit in."""

import csv
import json
from io import StringIO
from typing import Any

import pytest
from cadet import CadreClient
from httpx2 import Client, MockTransport, Request, Response
from pepkit import Cache
from pepkit.wikidata import Item, WikidataClient

from jobs.wd_positions import body_target, run
from tests.test_wd_person import Row, claim, entity, link
from tests.test_wd_soe import territory

ORG = {"P159": [link("Q64")]}
ITEMS = {
    "Q10": entity("Q10", "Minister", P17=[link("Q183")], P2389=[link("Q20")]),
    "Q11": entity("Q11", "Grand Cross", P17=[link("Q183")], P361=[link("Q21")]),
    "Q12": entity("Q12", "Elector", P17=[link("Q999")]),
    "Q13": entity("Q13", "Chancellor", P17=[link("Q183")], P2389=[link("Q183")]),
    "Q183": entity("Q183", "Germany", **ORG),
    "Q20": entity("Q20", "Ministry", **ORG),
    "Q21": entity("Q21", "Order of Merit"),
    "Q22": entity("Q22", "Lübeck", P159=[link("Q22")], P1082=[claim({"amount": "+1"})]),
    "Q23": entity("Q23", "Navy", P749=[link("Q24")]),
}


def item(**claims: list[Row]) -> Item:
    return Item("Q1", entity("Q1", "Office", **claims))


@pytest.mark.parametrize(
    "office, body",
    [
        (item(P2389=[link("Q20")]), "Q20"),
        (item(P361=[link("Q23")]), "Q23"),
        (item(P2389=[link("Q20")], P361=[link("Q23")]), "Q20"),
        (item(P361=[link("Q21")]), None),
        (item(P2389=[link("Q22")]), None),
        (item(P2389=[link("Q20"), link("Q23")]), None),
        (item(P361=[link("Q10")]), None),
    ],
    ids=[
        "directed-organisation",
        "part-of-organisation",
        "directed-before-part-of",
        "order-is-no-organisation",
        "town-is-no-organisation",
        "two-organisations-are-ambiguous",
        "office-is-no-organisation",
    ],
)
def test_body_is_the_one_organisation_an_office_sits_in(
    office: Item, body: str | None
) -> None:
    targets = {q: Item(q, ITEMS[q]) for q in ("Q10", "Q20", "Q21", "Q22", "Q23")}
    assert body_target(office, targets, {"Q10"}) == body


@pytest.mark.parametrize("write", [True, False], ids=["write", "dry-run"])
def test_positions_are_created_in_their_territory_with_untyped_bodies(
    write: bool,
) -> None:
    writes: list[tuple[str, Row]] = []

    def wikidata(request: Request) -> Response:
        keys = request.url.params["ids"].split("|")
        return Response(200, json={"entities": {k: ITEMS[k] for k in keys}})

    def cadre(request: Request) -> Response:
        path = request.url.path.removeprefix("/api/1/")
        if request.method == "PATCH":
            writes.append((path, json.loads(request.content)))
            return Response(201, json={"id": len(writes), "facts": {}})
        if path == "territories/r/wikidata/Q183":
            detail: dict[str, Any] = territory("Q183", 1).model_dump(mode="json") | {
                "facts": {}
            }
            return Response(200, json=detail)
        return Response(404, json={"detail": path})

    out = StringIO()
    with (
        Cache("sqlite://") as cache,
        Client(transport=MockTransport(wikidata)) as http,
        CadreClient(transport=MockTransport(cadre)) as client,
    ):
        wd = WikidataClient(cache, http)
        offices = ["Q10", "Q11", "Q12", "Q13"]
        run(client, wd, 1, offices, set(offices), write, out)
    rows = {r["qid"]: r for r in csv.DictReader(StringIO(out.getvalue()))}
    assert rows["Q10"]["body_action"] == "create"
    assert rows["Q11"]["body"] == ""
    assert rows["Q13"]["body"] == ""
    assert rows["Q12"]["decision"] == "skip: unresolved P17 territory Q999"
    if not write:
        assert writes == []
        return
    assert [path for path, _ in writes] == [
        "bodies/r/wikidata/Q20",
        "positions/r/wikidata/Q10",
        "positions/r/wikidata/Q11",
        "positions/r/wikidata/Q13",
    ]
    body, minister = writes[0][1], writes[1][1]
    assert body["territory"] == {"namespace": "wikidata", "key": "Q183"}
    assert "body_type_code" not in body
    assert minister["body"] == {"namespace": "wikidata", "key": "Q20"}
    assert "position_type_code" not in minister
