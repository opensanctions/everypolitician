"""What a source names is found in cadre if that is certain, and added if not."""

import json
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from cadet import CadreClient
from httpx2 import MockTransport, Request, Response
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from pepkit import Cache
from pepkit.keys import make_key
from pepkit.llm import Inference
from pepkit.resolve import BodyMention, OfficeMention, Plan, Resolver, Source, step
from pepkit.resolve.world import HITS

Row = dict[str, Any]
NOW = "2026-03-01T00:00:00Z"
TIMES = {"created_at": NOW, "updated_at": NOW, "changed_at": NOW}
SOURCE = Source("test", "test_job")
# Malta holds two places called Żebbuġ, and a town called Rabat.
PLACES = {1: "Malta", 2: "Żebbuġ", 3: "Żebbuġ", 4: "Rabat", 5: "Morocco", 6: "Global"}
CODES = {"mt": 1, "ma": 5, "zz": 6}


def words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.casefold()))


class Cadre:
    """A server that holds bodies and positions, and finds them by any shared word."""

    def __init__(self) -> None:
        self.rows: dict[str, dict[int, Row]] = {"bodies": {}, "positions": {}}
        self.writes: list[tuple[str, Row]] = []

    def add(self, resource: str, label: str, **values: Any) -> int:
        pk = 10 * (len(self.rows[resource]) + 1)
        own = (
            {"body_type_code": None, "parent_id": None}
            if resource == "bodies"
            else {"position_type_code": None, "body_id": None}
        )
        self.rows[resource][pk] = {
            **TIMES,
            "id": pk,
            "label": label,
            **own,
            "territory_id": 1,
            "receiving_territory_id": None,
            "status": "active",
            "dissolution_date": None,
            "expected_size": None,
            "records": [record("ep", str(pk))],
            "facts": {},
            **values,
        }
        return pk

    def find(self, resource: str, namespace: str, key: str) -> Row | None:
        return next(
            (
                row
                for row in self.rows[resource].values()
                if (namespace, key)
                in {(r["namespace"], r["key"]) for r in row["records"]}
            ),
            None,
        )

    def __call__(self, request: Request) -> Response:
        path = request.url.path.removeprefix("/api/1/").split("/")
        body = json.loads(request.content) if request.content else {}
        if request.method == "PATCH":
            return self.write(path[0], path[2], path[3], body)
        if path[0] == "territories":
            return self.territories(path[-1], body)
        kinds = {
            "body-types": [body_type("agency"), body_type("court")],
            "position-types": [position_type("agency.head"), position_type("honour")],
        }
        if path[0] in kinds:
            more = {"score": 1.0} if path[-1] == "_reconcile" else {}
            return page([{**kind, **more} for kind in kinds[path[0]]])
        if path[-1] == "_reconcile":
            wanted = words(" ".join(body["names"]))
            rows = [*self.rows[path[0]].values()]
            return page(
                [{**r, "score": 1.0} for r in rows if wanted & words(r["label"])][
                    : body["limit"]
                ]
            )
        if len(path) == 1:
            query = request.url.params
            rows = [
                row
                for row in self.rows[path[0]].values()
                if query.get("body_type")
                and row["body_type_code"] == query["body_type"]
                and str(row["territory_id"]) == query["territory"]
            ]
            return page(rows)
        row = (
            self.find(path[0], path[2], path[3])
            if path[1] == "r"
            else self.rows[path[0]].get(int(path[1]))
        )
        return Response(200, json=row) if row else Response(404, json={"detail": "no"})

    def territories(self, ref: str, query: Row) -> Response:
        if ref != "_reconcile":
            code = CODES.get(ref)
            return Response(200, json=territory(code or int(ref)))
        near = {1, 2, 3, 4} if query.get("territory") else set(PLACES)
        hits = [pk for pk in sorted(near) if PLACES[pk] == query["names"][0]]
        return page([{**territory(pk), "score": 1.0} for pk in hits])

    def write(self, resource: str, namespace: str, key: str, data: Row) -> Response:
        self.writes.append((resource, data))
        refs = [
            (namespace, key),
            *((r["namespace"], r["key"]) for r in data["same_as"]),
        ]
        row = next((r for ref in refs if (r := self.find(resource, *ref))), None)
        if row is None:
            row = self.rows[resource][self.add(resource, data["label"])]
        for ref in refs:
            if self.find(resource, *ref) is None:
                row["records"].append(record(*ref))
        row |= {k: v for k, v in data.items() if k in row and k != "facts"}
        if "body" in data:
            row["body_id"] = int(data["body"]["key"])
        return Response(200, json=row)


def page(rows: list[Row]) -> Response:
    # Lists never have facts.
    rows = [{k: v for k, v in row.items() if k != "facts"} for row in rows]
    return Response(
        200, json={"results": rows, "total": len(rows), "limit": 100, "offset": 0}
    )


def record(namespace: str, key: str) -> Row:
    return {"namespace": namespace, "key": key, "created_at": NOW, "updated_at": NOW}


def territory(pk: int) -> Row:
    top = pk in CODES.values()
    return {
        **TIMES,
        "id": pk,
        "code": next((c for c, id in CODES.items() if id == pk), None),
        "label": PLACES[pk],
        "level": "national" if top else "municipal",
        "is_country": top,
        "parent_id": None if top else 1,
        "status": "active",
        "population": None,
        "records": [record("ep", str(pk))],
        "facts": {},
    }


def body_type(code: str) -> Row:
    return {
        **TIMES,
        "code": code,
        "label": code,
        "description": None,
        "topics": [],
        "examples": [],
    }


def position_type(code: str) -> Row:
    kind = code.split(".")[0] if "." in code else None
    return {**body_type(code), "body_type_code": kind, "role": "head"}


class Models:
    """Answers each kind of question by a function of its prompt, and counts them."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.asked: list[str] = []
        self.prompts: list[str] = []
        self.pick: Callable[[str], Row] = apart
        self.mint: Row = {}
        self.whole = whole(None)
        self.place = choice(None)

    def respond(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        tool = info.output_tools[0]
        fields = tool.parameters_json_schema["properties"]
        prompt = str(getattr(messages[0].parts[-1], "content", ""))
        self.prompts.append(prompt)
        answer: Row
        if "groups" in fields:
            self.asked.append("pick")
            answer = self.pick(prompt)
        elif "entry" in fields:
            self.asked.append("whole")
            answer = self.whole
        elif "label" in fields:
            self.asked.append("mint")
            answer = {
                "label": f"New {mentions(prompt)[0]}",
                "type": None,
                "type_confidence": "high",
                "reason": "r",
                **self.mint,
            }
            if "basis" in fields:
                answer = {"basis": "source", **answer}
            if "is_body" in fields:
                answer = {"is_body": True, "international": False, **answer}
        else:
            self.asked.append("place")
            answer = self.place
        return ModelResponse(parts=[ToolCallPart(tool.name, answer)])


def mentions(prompt: str) -> list[str]:
    """Return the wordings a prompt lists, by either way of listing them."""
    part = prompt.split("# Candidates")[0].split("# Types")[0]
    return re.findall(r"^(?:\d+\.|\*) (.+)$", part, re.MULTILINE)


def group(*numbers: int, candidate: Any = None, sure: str = "high", **more: Any) -> Row:
    return {
        "mentions": list(numbers),
        "candidate": str(candidate) if candidate else None,
        "confidence": sure,
        "likely": [],
        "names": [],
        "reason": "r",
        **more,
    }


def apart(prompt: str) -> Row:
    return {"groups": [group(n) for n, _ in enumerate(mentions(prompt), 1)]}


def always(*groups: Row) -> Callable[[str], Row]:
    return lambda prompt: {"groups": list(groups)}


def whole(entry: int | None, confidence: str = "high") -> Row:
    return {"entry": entry, "confidence": confidence, "reason": "r"}


def choice(code: str | None, confidence: str = "high") -> Row:
    return {"code": code, "confidence": confidence, "reason": "r"}


@pytest.fixture
def server() -> Cadre:
    return Cadre()


@pytest.fixture
def cadre(server: Cadre) -> Iterator[CadreClient]:
    with CadreClient("http://cadre", "t", transport=MockTransport(server)) as client:
        yield client


@pytest.fixture
def models(tmp_path: Path) -> Models:
    return Models(tmp_path)


@pytest.fixture
def resolve(cadre: CadreClient, models: Models) -> Iterator[Callable[..., Plan]]:
    model = FunctionModel(models.respond)
    with (
        Cache(f"sqlite:///{models.path / 'cache.db'}") as cache,
        Inference(cache, concurrency=1, model=model) as llm,
    ):

        def run(*given: BodyMention | OfficeMention, source: Source = SOURCE) -> Plan:
            home = cadre.get_territory("mt")
            return Resolver(cadre, llm, "test", source).resolve(given, home)

        yield run


Resolve = Callable[..., Plan]


@pytest.mark.parametrize(
    "name, answer, expected, asked",
    [
        ("Malta", choice(None), 1, 0),
        ("Żebbuġ", choice("3"), 3, 1),
        ("Żebbuġ", choice("3", "medium"), None, 1),
        ("Rabat", choice("4"), 4, 1),
        ("Atlantis", choice(None), None, 0),
    ],
    ids=["country", "two-bearers", "doubt", "town-named-like-a-capital", "unknown"],
)
def test_an_office_needs_a_certain_territory(
    resolve: Resolve,
    models: Models,
    name: str,
    answer: Row,
    expected: int | None,
    asked: int,
) -> None:
    models.place = answer
    (office,) = resolve(OfficeMention("Mayor", territory=name)).positions
    assert models.asked.count("place") == asked
    assert (office.thing.territory.id if office.thing else None) == expected
    assert office.status == ("new" if expected else "open")


@pytest.mark.parametrize(
    "candidate, sure, status, likely",
    [
        (10, "high", "found", []),
        (10, "medium", "new", [10]),
        (None, "high", "new", []),
    ],
    ids=["certain", "doubt", "none"],
)
def test_a_match_in_doubt_becomes_new_and_names_its_likely_double(
    resolve: Resolve,
    server: Cadre,
    models: Models,
    candidate: int | None,
    sure: str,
    status: str,
    likely: list[int],
) -> None:
    server.add("bodies", "Bank of Malta")
    models.pick = always(group(1, candidate=candidate, sure=sure))
    (bank,) = resolve(BodyMention("Malta Bank", territory="Malta")).bodies
    assert (bank.status, [t.id for t in bank.likely]) == (status, likely)
    assert bank.thing and bank.thing.id == (10 if status == "found" else None)


@pytest.mark.parametrize(
    "title, minted, sure, picks, status, likely",
    [
        ("Ministru", "Finance Minister", "high", 1, "found", []),
        ("Ministru", "finance minister", "high", 1, "found", []),
        ("Ministru", "Finance Minister", "medium", 1, "new", [10]),
        ("Minister", "Finance Minister", None, 1, "new", [10]),
        ("Ministru", "Deputy Finance Minister", "high", 0, "new", []),
    ],
    ids=["certain", "case", "doubt", "refused-before", "another-name"],
)
def test_something_new_is_compared_with_what_has_the_name_it_gets(
    resolve: Resolve,
    server: Cadre,
    models: Models,
    title: str,
    minted: str,
    sure: str | None,
    picks: int,
    status: str,
    likely: list[int],
) -> None:
    server.add("positions", "Finance Minister")
    models.mint = {"label": minted}
    models.pick = lambda prompt: {
        "groups": [
            group(1, candidate=10, sure=sure)
            if sure and "* 10: " in prompt
            else group(1)
        ]
    }
    (minister,) = resolve(OfficeMention(title, territory="Malta")).positions
    assert (minister.status, [t.id for t in minister.likely]) == (status, likely)
    assert minister.thing and minister.thing.id == (10 if status == "found" else None)
    assert sum("* 10: " in p.split("# Candidates")[-1] for p in models.prompts) == picks


@pytest.mark.parametrize(
    "place, minted, status, label",
    [
        ("Malta", {}, "new", "Malta"),
        (None, {"international": True}, "new", "Global"),
        (None, {}, "open", None),
        ("Malta", {"is_body": False}, "none", None),
    ],
    ids=["given", "international", "no-territory", "not-a-body"],
)
def test_a_new_body_is_a_real_one_with_a_territory(
    resolve: Resolve,
    models: Models,
    place: str | None,
    minted: Row,
    status: str,
    label: str | None,
) -> None:
    models.mint = minted
    (fund,) = resolve(BodyMention("Fund", territory=place)).bodies
    assert fund.status == status
    assert (fund.thing.territory.label if fund.thing else None) == label


@pytest.mark.parametrize(
    "is_body, within", [(True, "New Fund"), (False, None)], ids=["body", "no-body"]
)
def test_an_office_sits_in_the_body_only_if_there_is_one(
    resolve: Resolve, models: Models, is_body: bool, within: str | None
) -> None:
    models.mint = {} if is_body else {"is_body": False}
    fund = BodyMention("Fund", territory="Malta")
    plan = resolve(OfficeMention("Chairman", body=fund, territory="Malta"))
    (chair,) = plan.positions
    assert chair.thing and (chair.thing.body and chair.thing.body.label) == within
    assert all("Fund" in prompt for prompt in models.prompts)


@pytest.mark.parametrize(
    "place, home, expected",
    [("Malta", True, "Global"), (None, True, "Global"), ("Malta", False, "Malta")],
    ids=["member-state-named", "none-named", "national-body"],
)
def test_an_office_in_an_international_body_lies_where_the_body_does(
    resolve: Resolve, models: Models, place: str | None, home: bool, expected: str
) -> None:
    models.mint = {"international": True}
    fund = BodyMention("Fund", territory=None if home else "Malta")
    (member,) = resolve(OfficeMention("Member", body=fund, territory=place)).positions
    assert member.thing and member.thing.territory.label == expected


@pytest.mark.parametrize(
    "guess, sure, stored",
    [("agency.head", "high", "agency.head"), ("agency.head", "medium", None)],
    ids=["certain", "doubt"],
)
def test_a_new_position_only_gets_a_type_that_is_certain(
    resolve: Resolve, models: Models, guess: str, sure: str, stored: str | None
) -> None:
    models.mint = {"type": guess, "type_confidence": sure}
    (office,) = resolve(OfficeMention("Director", territory="Malta")).positions
    assert office.thing and office.thing.type_code == stored
    assert (office.type_guess, office.type_confidence) == (guess, sure)


def test_a_type_that_cadre_lacks_is_never_accepted(
    resolve: Resolve, models: Models
) -> None:
    models.mint = {"type": "agency.boss"}
    (office,) = resolve(OfficeMention("Director", territory="Malta")).positions
    assert (office.status, office.thing) == ("open", None)


@pytest.mark.parametrize(
    "wrong",
    [
        [group(1)],
        [group(1, 2), group(2)],
        [group(1, 2, 3)],
        [group(1, 2, candidate=99)],
        [group(1, candidate=10), group(2, candidate=10)],
        [group(1, names=[{"mention": 2, "lang": None}]), group(2)],
    ],
    ids=[
        "left-out",
        "used-twice",
        "not-listed",
        "unknown-candidate",
        "shared-candidate",
        "name-of-another",
    ],
)
def test_an_answer_places_each_mention_once_on_things_that_exist(
    resolve: Resolve, server: Cadre, models: Models, wrong: list[Row]
) -> None:
    server.add("positions", "Finance Minister")
    answers = iter([wrong, [group(1, 2, candidate=10)]])
    models.pick = lambda prompt: {"groups": next(answers)}
    titles = ["Finance Minister", "Minister of Finance"]
    plan = resolve(*(OfficeMention(t, territory="Malta") for t in titles))
    assert [d.size for d in plan.positions] == [2]


def test_what_a_scope_adds_is_a_candidate_for_the_rest_of_it(
    resolve: Resolve, models: Models, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(step, "AT_ONCE", 1)
    answers = iter([group(1), group(1, candidate="new-1")])
    models.pick = lambda prompt: {"groups": [next(answers)]}
    titles = ["Finance Minister", "Minister of Finance"]
    plan = resolve(*(OfficeMention(t, territory="Malta") for t in titles))
    (minister,) = plan.positions
    assert [w.text for w in minister.wordings] == titles


def test_a_written_batch_is_remembered_without_asking(
    resolve: Resolve, cadre: CadreClient, server: Cadre, models: Models
) -> None:
    given = [
        OfficeMention(
            title, body=BodyMention("Fund", territory="Malta"), territory="Malta"
        )
        for title in ("Chair", "Chairman")
    ]
    first = resolve(*given)
    first.write(cadre)
    held = {name: len(rows) for name, rows in server.rows.items()}
    models.asked.clear()
    server.writes.clear()
    # Another batch, so that no answer comes from pepkit's own cache.
    second = resolve(*given[:1])
    second.write(cadre)
    assert models.asked == [] and server.writes == []
    assert {name: len(rows) for name, rows in server.rows.items()} == held
    (chair,) = second.positions
    assert chair.status == "found" and chair.thing
    assert chair.thing.id == first.of(given[0]).thing.id  # type: ignore[union-attr]


def test_a_body_is_written_before_the_positions_in_it(
    resolve: Resolve, cadre: CadreClient, server: Cadre
) -> None:
    fund = BodyMention("Fund", territory="Malta")
    resolve(OfficeMention("Chair", body=fund, territory="Malta")).write(cadre)
    assert [resource for resource, _ in server.writes] == ["bodies", "positions"]
    (chair,) = server.rows["positions"].values()
    assert chair["body_id"] in server.rows["bodies"]


def test_a_match_brings_the_names_that_cadre_lacks(
    resolve: Resolve, cadre: CadreClient, server: Cadre, models: Models
) -> None:
    server.add("positions", "Finance Minister")
    # The mentions are listed in this order.
    titles = ["Finance Minister", "minister", "Ministru tal-Finanzi"]
    names = [{"mention": 1, "lang": "eng"}, {"mention": 3, "lang": "mlt"}]
    models.pick = always(group(1, 2, 3, candidate=10, names=names))
    given = [OfficeMention(t, territory="Malta", url="http://w") for t in titles]
    resolve(*given).write(cadre)
    ((_, data),) = server.writes
    ((prop, facts),) = data["facts"].items()
    assert prop == "alias"
    assert [(f["value"], f["lang"], f["source_url"]) for f in facts] == [
        ("Ministru tal-Finanzi", "mlt", "http://w")
    ]


@pytest.mark.parametrize(
    "authoritative, label, body",
    [(False, "Finance Minister", 10), (True, "Minister of Finance", 20)],
    ids=["ordinary", "authoritative"],
)
def test_only_an_authoritative_source_replaces_what_cadre_holds(
    resolve: Resolve,
    cadre: CadreClient,
    server: Cadre,
    models: Models,
    authoritative: bool,
    label: str,
    body: int,
) -> None:
    server.add("bodies", "Treasury")
    server.add("bodies", "Ministry")
    server.add(
        "positions",
        "Finance Minister",
        body_id=10,
        records=[record("ep", "10"), record("wikidata", "Q1")],
    )
    server.rows["bodies"][20]["records"].append(record("wikidata", "Q2"))
    source = Source("wikidata", "test_job", authoritative=authoritative)
    ministry = BodyMention("Ministry", territory="Malta", id="Q2")
    office = OfficeMention("Minister of Finance", ministry, territory="Malta", id="Q1")
    resolve(office, source=source).write(cadre)
    held = server.rows["positions"][10]
    assert models.asked == []
    assert (held["label"], held["body_id"]) == (label, body)


def test_a_key_that_moved_to_another_thing_is_not_written(
    resolve: Resolve, cadre: CadreClient, server: Cadre
) -> None:
    """Writing it would merge the two."""
    plan = resolve(OfficeMention("Chair", territory="Malta"))
    taken = record("test", make_key(1, None, "Chair"))
    server.add("positions", "Usher", records=[record("ep", "10"), taken])
    plan.write(cadre)
    assert server.writes == []
    assert "is on 10" in plan.positions[0].notes[0]


@pytest.mark.parametrize(
    "label, bodies, answer, records",
    [
        ("Finance Minister", (None, None), [group(1, 2, candidate=10)], []),
        ("Finance Minister", (None, None), [group(1), group(2)], ["Q9"]),
        ("Finance Minister", ("Fund", "Treasury"), [group(1, candidate=10)], []),
        ("Treasurer", (None, None), [group(1, candidate=10)], []),
    ],
    ids=[
        "grouped",
        "candidate-has-another",
        "matched-from-two-scopes",
        "matched-by-the-name-they-get",
    ],
)
def test_two_identifiers_of_a_source_are_never_one_thing(
    resolve: Resolve,
    server: Cadre,
    models: Models,
    label: str,
    bodies: tuple[str | None, str | None],
    answer: list[Row],
    records: list[str],
) -> None:
    held = [record("ep", "10"), *(record("test", key) for key in records)]
    server.add("positions", label, records=held)
    models.mint = {"label": label}
    models.pick = lambda prompt: (
        {"groups": answer} if f"* 10: {label}" in prompt else apart(prompt)
    )
    given = [
        OfficeMention(
            title,
            body=BodyMention(body, territory="Malta") if body else None,
            territory="Malta",
            id=id,
        )
        for title, body, id in zip(
            ["Finance Minister", "Minister of Finance"], bodies, ["Q1", "Q2"]
        )
    ]
    plan = resolve(*given)
    assert [(d.status, d.size) for d in plan.positions] == [("new", 1), ("new", 1)]
    # A candidate that is out of the question isn't shown to the model at all.
    offered = any(f"{label} | type" in p for p in models.prompts)
    assert offered == (not records)


@pytest.mark.parametrize(
    "answer, statuses",
    [
        (whole(1), ["new", "found"]),
        (whole(1, "medium"), ["new", "new"]),
        (whole(None), ["new", "new"]),
    ],
    ids=["certain", "uncertain", "none"],
)
def test_of_several_entries_that_match_only_the_certain_whole_keeps_it(
    resolve: Resolve,
    server: Cadre,
    models: Models,
    answer: Row,
    statuses: list[str],
) -> None:
    held = server.add("positions", "Member of Parliament")
    models.pick = always(group(1, candidate=held))
    models.whole = answer
    # Two bodies are two scopes. Entries are numbered by title, so the seat comes first.
    given = [
        OfficeMention(
            title,
            body=BodyMention(body, territory="Malta", id=f"B{id}"),
            territory="Malta",
            id=id,
        )
        for title, body, id in [
            ("Member of Parliament for Gozo", "Gozo", "Q1"),
            ("Member of Parliament", "House", "Q2"),
        ]
    ]
    source = Source("test", "test_job", descriptive=True)
    plan = resolve(*given, source=source)
    assert [plan.of(m).status for m in given] == statuses
    assert [plan.of(m).likely == [] for m in given] == [s == "found" for s in statuses]


@pytest.mark.parametrize(
    "place, status, label",
    [("Malta", "new", "Chair"), (None, "open", None)],
    ids=["territory", "no-territory"],
)
def test_what_a_descriptive_source_adds_is_taken_as_it_stands(
    resolve: Resolve, models: Models, place: str | None, status: str, label: str | None
) -> None:
    source = Source("wikidata", "test_job", descriptive=True)
    fund = BodyMention("Fund", territory=place, id="Q1")
    office = OfficeMention("Chair", body=fund, territory="Malta", id="Q2")
    plan = resolve(office, source=source)
    assert models.asked == []
    ((body,), (chair,)) = plan.bodies, plan.positions
    assert body.status == status
    assert chair.thing and (chair.thing.label, chair.thing.type_code) == ("Chair", None)
    assert chair.thing.body is body.thing


@pytest.mark.parametrize("mention", [BodyMention, OfficeMention])
def test_a_thing_is_searched_by_all_its_names(
    resolve: Resolve,
    server: Cadre,
    models: Models,
    mention: type[BodyMention] | type[OfficeMention],
) -> None:
    for resource in ("bodies", "positions"):
        server.add(resource, "Ministru")
    models.pick = always(group(1, candidate=10))
    plan = resolve(mention("Minister", aliases=["Ministru"], territory="Malta"))
    assert [d.status for d in [*plan.bodies, *plan.positions]] == ["found"]


@pytest.mark.parametrize(
    "kind, territory, status",
    [("legislature", 1, "found"), ("legislature", 3, "new"), ("agency", 1, "new")],
    ids=["its-own", "of-another-territory", "another-type"],
)
def test_a_legislature_is_a_candidate_under_any_name(
    resolve: Resolve,
    server: Cadre,
    models: Models,
    kind: str,
    territory: int,
    status: str,
) -> None:
    server.add("bodies", "Parliament", body_type_code=kind, territory_id=territory)
    models.pick = lambda prompt: {
        "groups": [group(1, candidate=10 if "* 10: Parliament" in prompt else None)]
    }
    (body,) = resolve(BodyMention("Kamra tad-Deputati", territory="Malta")).bodies
    assert body.status == status


def test_other_entries_of_the_source_do_not_crowd_out_what_may_match(
    resolve: Resolve, server: Cadre, models: Models
) -> None:
    for number in range(HITS):
        other = record("test", f"Q{number}")
        server.add("positions", "Minister", records=[other])
    free = server.add("positions", "Finance Minister")
    models.pick = always(group(1, candidate=free))
    plan = resolve(OfficeMention("Minister of Finance", territory="Malta", id="Q99"))
    assert [d.status for d in plan.positions] == ["found"]
