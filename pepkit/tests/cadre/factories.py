from typing import Any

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
