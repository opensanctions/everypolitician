"""Wikidata entities and cadre records for the tests of several jobs."""

from datetime import date
from typing import Any

from cadet import Territory
from pepkit.wikidata import Item
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from jobs.wd_bodies.country import Country
from jobs.wd_bodies.discover import BUSINESS, MUNICIPAL, PARTY, SOE, SPORTS

Row = dict[str, Any]
NOW = "2026-03-01T00:00:00Z"
TIMES = {"created_at": NOW, "updated_at": NOW}
BASE: Row = {
    **TIMES,
    "changed_at": NOW,
    "label": "X",
    "status": "active",
    "records": [],
    "dissolution_date": None,
    "expected_size": None,
}


def label(value: str, language: str = "en") -> Row:
    return {"value": value, "language": language}


def claim(value: Any, rank: str = "normal", **limits: Row) -> Row:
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


def term(key: str, qid: str, rank: str = "normal", **qualifiers: Row) -> Row:
    return {"id": f"Q100${key}", **link(qid, rank, **qualifiers)}


def territory(qid: str, pk: int, parent: int | None = None) -> Territory:
    return Territory.model_validate(
        {
            **{
                k: v
                for k, v in BASE.items()
                if k not in ("dissolution_date", "expected_size")
            },
            "id": pk,
            "level": "national" if not parent else "municipal",
            "code": None,
            "is_country": not parent,
            "parent_id": parent,
            "population": None,
            "records": [{**TIMES, "namespace": "wikidata", "key": qid}],
        }
    )


def country() -> Country:
    return Country.from_territories(
        "Q183",
        [territory("Q183", 1), territory("Q9", 2, 1), territory("Q7", 3)],
        {
            SOE: {SOE},
            "Q800": {SOE},
            MUNICIPAL: {MUNICIPAL},
            PARTY: {PARTY},
            SPORTS: {SPORTS},
            BUSINESS: {BUSINESS},
            "Q811979": {"Q811979"},
            "Q192350": {"Q192350"},
            "Q111302220": {"Q111302220"},
            "Q130285198": {"Q130285198"},
            "Q835400": {"Q835400", SOE},
        },
        date(2026, 1, 1),
    )


def company(**claims: list[Row]) -> Item:
    defaults = {"P31": [link(SOE)], "P17": [link("Q183")]}
    return Item("Q100", entity("Q100", "Example", **(defaults | claims)))


def _name(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    prompt = str(getattr(messages[0].parts[-1], "content", ""))
    lines = dict(line.split(": ", 1) for line in prompt.splitlines())
    answer = {
        "name": f"{lines['Kind of role']} of {lines['Body']}",
        "basis": "source",
        "reason": "r",
    }
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, answer)])


# Names a position by its role and body, as a model would in the simplest case.
NAMER = FunctionModel(_name)
