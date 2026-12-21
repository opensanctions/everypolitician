import json
import sys
from datetime import date
from pathlib import Path
from threading import Barrier
from typing import Any

import pytest
import yaml
from cadet import CadreClient, Level, Territory
from httpx2 import Client, MockTransport, Request, Response
from pepkit import Cache
from pepkit.wikidata import Item, SparqlClient, WikidataClient

from jobs.wd_territories import lau
from jobs.wd_territories.__main__ import main
from jobs.wd_territories.inventory import (
    MembershipIndex,
    Unit,
    discover,
    outside_inventory,
    refines,
    resolve,
)
from jobs.wd_territories.publish import TEST_URL, publish, verify, writable
from jobs.wd_territories.spec import COUNTRIES, Loader, Spec, load
from tests.test_wd_person import claim, entity, label, link, when


def test_country_rules(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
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

    source = tmp_path / "si.csv"
    source.write_text(
        "EU LAU CODE;LAU NAME NATIONAL;POPULATION\nSI_085;Novo mesto;51000\nSI_002;Beltinci;8000\n"
    )
    slovenia = load("si")
    areas = lau.read(slovenia, tmp_path)
    city = coded("Q398116", "municipality", "085")
    city.codes = {"P300": {"SI-085"}}
    city.population = 49000
    result = tmp_path / "si.lau.csv"
    assert lau.compare(slovenia, [city], areas, result) == {
        "matched": 1,
        "official only": 1,
    }
    assert "different sides of 50000" in result.read_text()
    assert city.population == 49000 and not city.issue
    source.write_text(source.read_text() + "SI_085;Duplicate;51000\n")
    with pytest.raises(ValueError, match="duplicate LAU code"):
        lau.read(slovenia, tmp_path)

    monkeypatch.setenv("CADRE_API_URL", "https://api.everypolitician.org")
    for args, reason in [
        (["--write"], "requires CADRE_API_URL"),
        (["--resume"], "requires --write"),
        (["--workers", "0"], "workers"),
        (["--rate", "nan"], "rate"),
    ]:
        monkeypatch.setattr(sys, "argv", ["wd_territories", "mt", *args])
        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == 2
        assert reason in capsys.readouterr().err


def test_current_hierarchy() -> None:
    spec = load("mt")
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
                        for n in range(10, 14)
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
        assert [u.qid for u in rows if not u.issue] == ["Q10", "Q11", "Q20"]
        assert graph["Q10"].parent == "Q233"
        assert graph["Q10"].label == "Samtgemeinde Basdahl"
        assert graph["Q20"].parent == "Q10"
        assert (
            graph["Q20"].population == 50000 and graph["Q20"].observed == "2023-01-01"
        )
        assert graph["Q21"].issue == "ambiguous parent"
        assert graph["Q22"].issue == "unconfirmed kind"
        assert graph["Q12"].issue == "dissolved"
        assert graph["Q13"].issue == "cycle"

        restricted = spec.model_copy(deep=True)
        restricted.kinds["region"].required_identifier = "P374"
        sample = {
            q: Unit.read(Item(q, area(int(q[1:]), [233])), date(2026, 1, 1))
            for q in ["Q40", "Q41", "Q42"]
        }
        for u in sample.values():
            u.kind = "region"
        sample["Q40"].codes = sample["Q41"].codes = {"P374": {"00001"}}
        held = resolve(restricted, sample, [root])
        assert [u.issue for u in held] == [
            "duplicate P374 00001",
            "duplicate P374 00001",
            "missing or ambiguous P374",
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
                assert set(writes) == {"Q10", "Q11"}
            writes[key] = json.loads(req.content)
            return Response(
                201 if key != "Q20" else 200,
                json={"facts": writes[key].get("facts", {})},
            )

        graph["Q20"].existing = root.model_copy(
            update={"records": [root.records[0].model_copy(update={"key": "Q20"})]}
        )
        with CadreClient(TEST_URL, "test", transport=MockTransport(capture)) as client:
            assert publish(client, cache, spec, rows, workers=2) == {
                "created": 2,
                "updated": 1,
            }
            assert set(writes) == {"Q10", "Q11", "Q20"}
            assert writes["Q10"]["parent"] == {"namespace": "wikidata", "key": "Q233"}
            assert writes["Q10"]["level"] == "regional"
            assert writes["Q10"]["facts"]["name"][0]["origin"] == "wd_territories"
            assert writes["Q20"]["population"] == 50000
            assert set(writes["Q20"]) == {"population", "audit"}
            stored = [root]
            for key, parent, level in [
                ("Q10", 1, Level.regional),
                ("Q11", 1, Level.regional),
                ("Q20", 10, Level.municipal),
            ]:
                record = root.records[0].model_copy(update={"key": key})
                current = previous.model_copy(
                    update={
                        "id": int(key[1:]),
                        "records": [record],
                        "parent_id": parent,
                        "level": level,
                        "population": graph[key].population,
                    }
                )
                graph[key].existing = current
                stored.append(current)
            assert verify(spec, rows, stored) == 3
            with pytest.raises(RuntimeError, match="Q20"):
                verify(spec, rows, stored[:-1])
            writes.clear()
            assert publish(client, cache, spec, rows, resume=True) == {"present": 3}
            assert not writes
            graph["Q10"].revision += 1
            with pytest.raises(ValueError, match="Reinspect"):
                publish(client, cache, spec, rows)


@pytest.mark.parametrize(
    ("url", "allowed"),
    [
        (TEST_URL, True),
        (TEST_URL + "/", True),
        ("http://boko:8000", True),
        ("http://localhost:8000/", True),
        ("https://api.everypolitician.org", False),
        ("", False),
    ],
)
def test_write_only_outside_production(url: str, allowed: bool) -> None:
    assert writable(url) is allowed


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
