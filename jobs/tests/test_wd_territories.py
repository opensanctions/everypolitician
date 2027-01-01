import json
import sys
from datetime import date
from threading import Barrier
from typing import Any

import pytest
import yaml
from cadet import CadreClient, Level, Status, Territory
from httpx2 import Client, MockTransport, Request, Response
from pepkit import Cache
from pepkit.wikidata import Item, SparqlClient, WikidataClient

from jobs.wd_territories.__main__ import main
from jobs.wd_territories.inventory import (
    MembershipIndex,
    Unit,
    discover,
    outside_inventory,
    refines,
    resolve,
)
from jobs.wd_territories.publish import publish, relevel, verify
from jobs.wd_territories.spec import COUNTRIES, Loader, Override, Spec, load
from tests.factories import claim, entity, label, link, when


def test_country_rules(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for path in COUNTRIES.glob("*.yml"):
        spec = load(path.stem)
        assert set(spec.order()) == spec.kinds.keys()
    spec = load("mt")
    assert load("de").overrides["Q64"].kind == "land"
    assert load("fr").overrides["Q16665897"].parent == "Q18338206"
    assert spec.kinds["local_council"].children_of == "region"
    assert load("dk").root == "Q35"
    with pytest.raises(ValueError, match="does not identify"):
        Spec.model_validate(dict(spec.model_dump(), wikidata_country="Q35"))
    for change in (
        {"parents": ["missing"]},
        {"parents": ["local_council"]},
        {"parents": ["region"]},
        {"rigour": "yes"},
        {"classes": {"unknown": "test"}},
        {"typo": 1},
    ):
        data = spec.model_dump()
        data["kinds"]["region"].update(change)
        with pytest.raises(ValueError):
            Spec.model_validate(data)
    with pytest.raises(ValueError, match="Duplicate"):
        yaml.load("country: de\ncountry: fr", Loader=Loader)

    rule = load("fr").membership
    assert rule is not None

    def coded(qid: str, kind: str, code: str) -> Unit:
        prop = rule.parents.get(kind, rule.identifier)
        raw = entity(
            qid,
            kind,
            **{prop: [{"rank": "normal", "mainsnak": {"datavalue": {"value": code}}}]},
        )
        unit = Unit.read(Item(qid, raw), date(2026, 12, 14), [prop])
        unit.kind = kind
        return unit

    gironde = coded("Q12526", "department", "33")
    bordeaux = coded("Q1117116", "epci", "243300316")
    paris = coded("Q16665915", "metropolis", "200054781")
    crossing = coded("Q101", "epci", "200030435")
    units = [
        gironde,
        bordeaux,
        paris,
        crossing,
        coded("Q13917", "region", "11"),
        coded("Q18678082", "region", "75"),
    ]
    index = MembershipIndex(rule, units)
    for body, expected in [(bordeaux, {"Q12526"}), (paris, set()), (crossing, set())]:
        choices: dict[str, set[str]] = {"department": set(), "region": set()}
        index.check(body, choices)
        assert choices["department"] == expected
        if body is paris:
            assert choices["region"] == {"Q13917"}
    assert crossing.issue == "no common parent"
    index.check(bordeaux, {"department": {"Q444"}, "region": set()})
    assert bordeaux.issue == "membership conflict"

    start = entity("Q131281582", "Eastern Denmark", P571=[when("2027-01-01")])
    region = Item(start["id"], start)
    assert Unit.read(region, date(2026, 12, 31)).status == "future"
    assert Unit.read(region, date(2027, 1, 1)).status == "active"

    monkeypatch.setattr(sys, "argv", ["wd_territories", "mt", "--resume"])
    with pytest.raises(SystemExit):
        main()
    assert "requires --write" in capsys.readouterr().err


def test_current_hierarchy() -> None:
    spec = load("mt")
    spec.overrides["Q15"] = Override(kind="region", note="Changed its class only")
    spec.exclude["Q15"] = "Seen, but kept out of the writes below"
    root = Territory.model_validate(
        {
            "id": 1,
            "level": "national",
            "is_country": True,
            "code": "mt",
            "label": "Malta",
            "parent_id": None,
            "population": None,
            "status": "active",
            "changed_at": "2026-01-01",
            "updated_at": "2026-01-01",
            "created_at": "2026-01-01",
            "records": [
                {
                    "namespace": "wikidata",
                    "key": "Q233",
                    "created_at": "2026-01-01",
                    "updated_at": "2026-01-01",
                }
            ],
        }
    )

    def area(n: int, parents: list[int], **props: Any) -> dict[str, Any]:
        return entity(
            f"Q{n}",
            f"Unit {n}",
            P17=[link("Q233")],
            P131=[link(f"Q{p}") for p in parents],
            **props,
        )

    region = [link("Q7309296")]
    items = [
        area(10, [30], P31=region, P150=[link("Q20"), link("Q21"), link("Q22")]),
        area(11, [233], P31=region, P150=[link("Q21")]),
        area(12, [233], P31=region, P576=[when("2010-01-01")]),
        area(13, [31], P31=region),
        area(14, [233], P31=[link("Q7309296", P582=when("2010-01-01"))]),
        area(15, [233], P31=[link("Q7309296", P582=when("2010-01-01"))]),
        area(
            20,
            [10],
            P1082=[
                claim({"amount": "+60000"}, P585=when("2024-01-01")),
                claim({"amount": "+53000"}, "preferred", P585=when("2021-01-01")),
                claim({"amount": "+50000"}, "preferred", P585=when("2023-01-01")),
            ],
        ),
        area(21, [10, 11]),
        area(22, [11]),
        area(30, [233]),
        area(31, [31]),
    ]
    items[0]["labels"] = {
        "nds": label("Samtgemeen Basdaal", "nds"),
        "de": label("Samtgemeinde Basdahl", "de"),
    }

    def serve(request: Request) -> Response:
        return Response(
            200,
            json={
                "results": {
                    "bindings": [
                        {
                            "item": {
                                "type": "uri",
                                "value": f"http://www.wikidata.org/entity/Q{n}",
                            }
                        }
                        for n in range(10, 16)
                    ]
                }
            },
        )

    with Cache("sqlite://") as cache, Client(transport=MockTransport(serve)) as http:
        cache.put_items({item["id"]: item for item in items})
        graph = discover(
            spec,
            WikidataClient(cache, http),
            SparqlClient(cache, http),
            date(2026, 1, 1),
        )
        rows = resolve(spec, graph, [root])
        assert [u.qid for u in rows if not u.issue] == [
            "Q10",
            "Q11",
            "Q20",
            "Q12",
            "Q14",
        ]
        assert graph["Q10"].parent == "Q233"
        assert graph["Q10"].label == "Samtgemeinde Basdahl"
        assert graph["Q20"].parent == "Q10"
        assert (
            graph["Q20"].population == 50000 and graph["Q20"].observed == "2023-01-01"
        )
        assert graph["Q21"].issue == "ambiguous parent"
        assert graph["Q22"].issue == "unconfirmed kind"
        assert graph["Q12"].status == graph["Q14"].status == "dissolved"
        assert graph["Q14"].ended == "2010-01-01"
        assert graph["Q15"].status == "active"
        assert graph["Q12"].parent == "Q233"
        assert graph["Q13"].issue == "cycle"

        restricted = spec.model_copy(deep=True)
        restricted.kinds["region"].required_identifier = "P374"
        restricted.overrides["Q43"] = Override(kind="region", note="New")
        sample = {
            q: Unit.read(Item(q, area(int(q[1:]), [233])), date(2026, 1, 1))
            for q in ["Q40", "Q41", "Q42", "Q43"]
        }
        for u in sample.values():
            u.kind = "region"
        sample["Q40"].codes = sample["Q41"].codes = {"P374": {"00001"}}
        held = resolve(restricted, sample, [root])
        assert [u.issue for u in held] == [
            "duplicate P374 00001",
            "duplicate P374 00001",
            "missing or ambiguous P374",
            "",
        ]

        previous = root.model_copy(
            update={
                "id": 2,
                "code": None,
                "parent_id": root.id,
                "records": [root.records[0].model_copy(update={"key": "Q20"})],
            }
        )
        assert not outside_inventory(spec, rows, [root, previous])
        assert outside_inventory(spec, [], [root, previous]) == [previous]

        writes: dict[str, Any] = {}
        siblings = Barrier(2, timeout=5)

        def capture(req: Request) -> Response:
            assert req.method == "PATCH"
            key = req.url.path.split("/")[-1]
            if key in {"Q10", "Q11"}:
                siblings.wait()
            else:
                assert {"Q10", "Q11"} <= set(writes)
            writes[key] = json.loads(req.content)
            return Response(
                201 if key != "Q20" else 200,
                json={"facts": writes[key].get("facts", {})},
            )

        graph["Q20"].existing = root.model_copy(
            update={"records": [root.records[0].model_copy(update={"key": "Q20"})]}
        )
        with CadreClient(
            "http://cadre", "test", transport=MockTransport(capture)
        ) as client:
            assert publish(client, cache, spec, rows) == {
                "created": 4,
                "updated": 1,
            }
            assert set(writes) == {"Q10", "Q11", "Q12", "Q14", "Q20"}
            assert writes["Q12"]["status"] == "dissolved"
            assert writes["Q14"]["dissolution_date"] == "2010-01-01"
            assert writes["Q10"]["parent"] == {"namespace": "wikidata", "key": "Q233"}
            assert writes["Q10"]["level"] == "subregional"
            assert writes["Q10"]["facts"]["name"][0]["origin"] == "wd_territories"
            assert writes["Q20"]["population"] == 50000
            assert set(writes["Q20"]) == {"population", "audit"}
            stored = [root]
            for key, parent, level, status in [
                ("Q10", 1, Level.subregional, Status.active),
                ("Q11", 1, Level.subregional, Status.active),
                ("Q12", 1, Level.subregional, Status.dissolved),
                ("Q14", 1, Level.subregional, Status.dissolved),
                ("Q20", 10, Level.municipal, Status.active),
            ]:
                record = root.records[0].model_copy(update={"key": key})
                current = previous.model_copy(
                    update={
                        "id": int(key[1:]),
                        "records": [record],
                        "parent_id": parent,
                        "level": level,
                        "status": status,
                        "dissolution_date": graph[key].ended,
                        "population": graph[key].population,
                    }
                )
                graph[key].existing = current
                stored.append(current)
            assert verify(spec, rows, stored) == 5
            with pytest.raises(RuntimeError, match="Q20"):
                verify(spec, rows, stored[:-1])
            writes.clear()
            assert publish(client, cache, spec, rows, resume=True) == {"present": 5}
            assert not writes
            graph["Q10"].revision += 1
            with pytest.raises(ValueError, match="Reinspect"):
                publish(client, cache, spec, rows)


def stored(id: int, qid: str, parent: int | None, code: str | None = None) -> Territory:
    return Territory.model_validate(
        {
            "id": id,
            "level": "municipal",
            "is_country": False,
            "code": code,
            "label": qid,
            "parent_id": parent,
            "population": None,
            "status": "active",
            "changed_at": "2026-01-01",
            "updated_at": "2026-01-01",
            "created_at": "2026-01-01",
            "records": [
                {
                    "namespace": "wikidata",
                    "key": qid,
                    "created_at": "2026-01-01",
                    "updated_at": "2026-01-01",
                }
            ],
        }
    )


@pytest.mark.parametrize(
    ("old_parent", "district_in_cadre", "code", "moved"),
    [
        pytest.param(2, False, None, True, id="into a new inserted tier"),
        pytest.param(2, True, None, True, id="into a published inserted tier"),
        pytest.param(1, False, None, True, id="from the country root"),
        pytest.param(9, False, None, False, id="sideways"),
        pytest.param(2, False, "xx-01", False, id="rigour territory"),
    ],
)
def test_move_only_into_inserted_tier(
    old_parent: int, district_in_cadre: bool, code: str | None, moved: bool
) -> None:
    """A published unit changes parent only to a tier inside its current parent."""

    def unit(qid: str, parent: str) -> Unit:
        u = Unit(qid, qid, set(), set(), set(), set(), None, None, None)
        u.parent = parent
        return u

    graph = {
        "Q2": unit("Q2", "Q1"),
        "Q3": unit("Q3", "Q2"),
        "Q4": unit("Q4", "Q3"),
    }
    existing = {
        "Q1": stored(1, "Q1", None, "xx"),
        "Q2": stored(2, "Q2", 1),
        "Q9": stored(9, "Q9", 1),
    }
    if district_in_cadre:
        existing["Q3"] = stored(3, "Q3", 2)
    graph["Q4"].existing = stored(4, "Q4", old_parent, code)
    assert refines(graph["Q4"], graph, existing, "Q1") is moved


@pytest.fixture
def tiers() -> Spec:
    """A country of regions, counties, towns and a leaf tier of districts."""
    return Spec.model_validate(
        {
            "country": "mt",
            "kinds": {
                "region": {
                    "label": "R",
                    "rigour": True,
                    "level": "regional",
                    "parents": ["country"],
                },
                "county": {
                    "label": "C",
                    "rigour": True,
                    "level": "subregional",
                    "parents": ["region"],
                },
                "district": {
                    "label": "D",
                    "rigour": True,
                    "level": "subregional",
                    "parents": ["county"],
                    "leaf": True,
                },
                "town": {
                    "label": "T",
                    "rigour": True,
                    "level": "municipal",
                    "parents": ["county", "region"],
                },
            },
            "overrides": {
                "Q24": {
                    "kind": "county",
                    "status": "dissolved",
                    "successor": "Q20",
                    "note": "Merged",
                }
            },
            "aliases": {"Q29": {"of": "Q20", "note": "Same county"}},
        }
    )


def placed(qid: str, kind: str, *parents: str, status: str = "active") -> Unit:
    issue = "" if status == "active" else status
    unit = Unit(qid, qid, set(), {"Q233"}, set(parents), set(), None, None, None)
    unit.kind, unit.status, unit.issue = kind, status, issue
    return unit


@pytest.mark.parametrize(
    ("parents", "status", "published_under", "expected"),
    [
        pytest.param(["Q30"], "active", None, "Q20", id="past a leaf tier"),
        pytest.param(["Q29"], "active", None, "Q20", id="through an alias"),
        pytest.param(["Q24"], "active", None, "Q20", id="in a successor"),
        pytest.param(["Q20", "Q23"], "active", None, "Q20", id="not in an ended tier"),
        pytest.param(["Q23"], "active", None, None, id="held in an ended tier alone"),
        pytest.param(["Q20"], "active", "Q23", "Q20", id="out of a dissolved parent"),
        pytest.param(["Q20"], "active", "Q21", None, id="not out of one in use"),
        pytest.param(["Q20"], "dissolved", None, "Q20", id="ended, last parent in use"),
        pytest.param(["Q23"], "dissolved", None, "Q10", id="ended with its parent"),
        pytest.param(
            ["Q41"], "dissolved", None, "Q20", id="ended, merged into another"
        ),
        pytest.param(["Q9"], "dissolved", None, "Q233", id="ended, no parent known"),
        pytest.param(["Q20"], "dissolved", "Q21", "Q21", id="ended, stays published"),
    ],
)
def test_parent_is_the_narrowest_government_in_use(
    tiers: Spec,
    parents: list[str],
    status: str,
    published_under: str | None,
    expected: str | None,
) -> None:
    units = [
        placed("Q10", "region", "Q233"),
        placed("Q20", "county", "Q10"),
        placed("Q21", "county", "Q10"),
        placed("Q23", "county", "Q10", status="dissolved"),
        placed("Q24", "county", "Q10", status="dissolved"),
        placed("Q30", "district", "Q20"),
        placed("Q40", "town", *parents, status=status),
        placed("Q41", "town", "Q20"),
    ]
    root = stored(1, "Q233", None, "mt")
    ids = {"Q10": 2, "Q20": 3, "Q21": 4, "Q23": 5}
    known = [root, stored(2, "Q10", 1)]
    known += [stored(ids[q], q, 2) for q in ("Q20", "Q21", "Q23")]
    if published_under:
        known.append(stored(9, "Q40", ids[published_under]))
    graph = {u.qid: u for u in units}
    resolve(tiers, graph, known)
    town = graph["Q40"]
    assert (None if town.issue else town.parent) == expected


@pytest.mark.parametrize(
    ("holder", "issue"),
    [
        pytest.param("Q233", "shared cadre record", id="the country"),
        pytest.param("Q21", "shared cadre record", id="another unit"),
        pytest.param(None, "", id="none"),
    ],
)
@pytest.mark.parametrize("status", ["active", "dissolved"])
def test_unit_is_held_when_its_record_is_on_another_territory(
    tiers: Spec, holder: str | None, issue: str, status: str
) -> None:
    known = {
        "Q233": stored(1, "Q233", None, "mt"),
        "Q10": stored(2, "Q10", 1),
        "Q21": stored(3, "Q21", 2),
    }
    if holder:
        territory = known[holder]
        extra = territory.records[0].model_copy(update={"key": "Q22"})
        known[holder] = territory.model_copy(
            update={"records": [*territory.records, extra]}
        )
    units = [
        placed("Q10", "region", "Q233"),
        placed("Q20", "county", "Q10"),
        placed("Q21", "county", "Q10"),
        placed("Q22", "county", "Q10", status=status),
        placed("Q24", "county", "Q10", status="dissolved"),
    ]
    graph = {u.qid: u for u in units}
    resolve(tiers, graph, known.values())
    assert graph["Q22"].issue == issue


@pytest.mark.parametrize(
    ("old", "new", "order"),
    [
        pytest.param("regional", "municipal", ["Q40", "Q20"], id="lowered"),
        pytest.param("municipal", "regional", ["Q20", "Q40"], id="raised"),
    ],
)
def test_levels_change_without_a_child_above_its_parent(
    tiers: Spec, old: str, new: str, order: list[str]
) -> None:
    units = [placed("Q20", "county", "Q10"), placed("Q40", "town", "Q20")]
    for n, unit in enumerate(units):
        unit.existing = stored(n, unit.qid, None).model_copy(
            update={"level": Level(old)}
        )
        unit.level, unit.relevel = new, True
    sent: list[str] = []

    def capture(req: Request) -> Response:
        assert json.loads(req.content)["level"] == new
        sent.append(req.url.path.split("/")[-1])
        return Response(200, json={})

    with CadreClient("http://cadre", "test", transport=MockTransport(capture)) as c:
        assert relevel(c, tiers, units) == 2
    assert sent == order
