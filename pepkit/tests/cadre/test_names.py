"""An office without an item is only published under a name of its own."""

from unittest.mock import Mock

import pytest
from pydantic_ai.exceptions import AgentRunError

from pepkit.cadre.names import name_offices
from pepkit.cadre.publish import Publisher
from pepkit.llm import Answer, Failure
from pepkit.naming import Basis, PositionName
from pepkit.wikidata import Item
from pepkit.wikidata.positions import Position, Role, Roles
from pepkit.wikidata.tenures import Body

CHAIR, HEAD = Role("chair", "Chair"), Role("head", "Director")


def named(role: Role, name: str, basis: Basis = "source") -> Answer[PositionName]:
    output = PositionName(name=name, basis=basis, reason="r")
    return Answer(f"Q1 {role.key}", output, False)


@pytest.mark.parametrize(
    "answers, names, issues",
    [
        (
            [named(CHAIR, "Chair of X"), named(HEAD, "Director of X")],
            ["Chair of X", "Director of X"],
            [],
        ),
        (
            [named(CHAIR, "Chair of X"), named(HEAD, "Warden of X", "knowledge")],
            ["Chair of X", "Warden of X"],
            ["review title Warden of X: r"],
        ),
        (
            [named(CHAIR, "Head of X"), named(HEAD, "head of X")],
            [None, None],
            [
                "another role is also named Head of X",
                "another role is also named head of X",
            ],
        ),
        (
            [named(CHAIR, "Chair of X"), Failure("Q1 head", AgentRunError("down"))],
            ["Chair of X", None],
            ["no name from the model: down"],
        ),
    ],
    ids=["named", "title-to-review", "same-name", "no-answer"],
)
def test_offices_are_named_or_an_issue_says_why_not(
    answers: list[Answer[PositionName] | Failure],
    names: list[str | None],
    issues: list[str],
) -> None:
    item = Item("Q1", {"id": "Q1", "labels": {}, "descriptions": {}, "claims": {}})
    body = Body(item, "mt", Roles({}, {}))
    body.offices = {r: Position(r, terms=[Mock(prop="P488")]) for r in (CHAIR, HEAD)}
    llm, wd = Mock(), Mock()
    llm.ask_all.return_value = iter(answers)
    wd.fetch_items.return_value = {}
    job = Publisher("test", "soe", "test-seat", {"mt": Mock(label="Malta")})
    name_offices(llm, "test", wd, job, [body])
    assert [o.name and o.name.value for o in body.offices.values()] == names
    assert [reason for _, reason in body.issues] == issues


@pytest.mark.parametrize("role, told", [(HEAD, True), (CHAIR, False)])
def test_a_property_only_explains_the_role_it_stands_for(
    role: Role, told: bool
) -> None:
    item = Item("Q1", {"id": "Q1", "labels": {}, "descriptions": {}, "claims": {}})
    body = Body(item, "mt", Roles({"P1037": HEAD}, {}))
    body.offices = {role: Position(role, terms=[Mock(prop="P1037")])}
    llm, wd = Mock(), Mock()
    llm.ask_all.return_value = iter([])
    wd.fetch_items.return_value = {}
    job = Publisher("test", "soe", "test-seat", {"mt": Mock(label="Malta")})
    name_offices(llm, "test", wd, job, [body])
    (question,) = llm.ask_all.call_args.args[1]
    assert ("the person who manages the body" in question.prompt) == told
