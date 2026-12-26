from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from pepkit.refdata import ENV
from pepkit.wikidata import Claim
from pepkit.wikidata.positions import generic_positions, vocabulary


def link(qid: str, **qualifiers: dict[str, Any]) -> dict[str, Any]:
    return {
        "mainsnak": {"datavalue": {"value": {"id": qid}}},
        "rank": "normal",
        "qualifiers": {p: [q["mainsnak"]] for p, q in qualifiers.items()},
    }


@pytest.fixture
def fresh() -> Iterator[None]:
    vocabulary.cache_clear()
    yield
    vocabulary.cache_clear()


@pytest.mark.parametrize(
    ("kind", "prop", "qualifier", "key"),
    [
        ("soe", "P169", None, "ceo"),
        ("soe", "P1037", None, "director"),
        ("soe", "P488", None, "chair"),
        ("soe", "P5052", None, "supervisory-member"),
        ("soe", "P5052", "Q15818143", "supervisory-chair"),
        ("soe", "P5052", "Q140686", "supervisory-chair"),
        ("soe", "P5052", "Q1127270", "supervisory-deputy"),
        ("soe", "P3320", None, "board-member"),
        ("soe", "P3320", "Q63858690", "supervisory-member"),
        ("soe", "P3320", "Q1127270", "deputy-chair"),
        ("soe", "P3320", "Q141755781", "executive-member"),
        ("soe", "P3320", "Q2824523", "board-member"),
        ("soe", "P3320", "Q19940089", "managing-director"),
        ("soe", "P3320", "Q1234", None),
        ("soe", "P3320", "unknown", None),
        ("party", "P3320", "Q388338", "treasurer"),
        ("party", "P3320", "Q123", None),
    ],
)
def test_seat_qualifiers_refine_the_role(
    kind: str, prop: str, qualifier: str | None, key: str | None
) -> None:
    roles = vocabulary(kind).roles
    q = (
        link(qualifier)
        if qualifier and qualifier != "unknown"
        else {"mainsnak": {"snaktype": "somevalue"}}
    )
    claim = link("Q42", P2868=q) if qualifier else link("Q42")
    role = roles.qualify(roles.seats[prop], Claim(claim))
    assert (role.key if role else None) == key
    if qualifier:
        claim["qualifiers"]["P2868"].append(link("Q9999")["mainsnak"])
        assert roles.qualify(roles.seats[prop], Claim(claim)) is None


@pytest.mark.parametrize(
    ("kind", "body", "section", "qid", "alignment"),
    [
        ("party", None, "seats", "P488", None),
        ("party", None, "generic", "Q1553195", "party.head"),
        ("soe", None, "generic", "Q623268", "soe.senior_executive"),
        ("soe", None, "generic", "Q428322", "soe.head"),
        ("soe", None, "generic", "Q1255921", None),
        ("io", "Q8880", "seats", "P3975", "io.senior_official"),
        ("io", "Q1065", "seats", "P3975", "io.head"),
    ],
    ids=[
        "party chair",
        "party leader",
        "soe cfo",
        "soe chair and ceo",
        "soe president",
        "commission secretary-general",
        "un secretary-general",
    ],
)
def test_roles_align_to_position_types(
    kind: str, body: str | None, section: str, qid: str, alignment: str | None
) -> None:
    known = vocabulary(kind)
    roles = known.bodies[body].roles if body else known.roles
    assert known.alignments.get(getattr(roles, section)[qid].key) == alignment


def test_reviewed_bodies_extend_the_shared_roles() -> None:
    commission = vocabulary("io").bodies["Q8880"]
    assert commission.scope == "eu"
    roles = commission.roles
    assert roles.offices["Q8882"] == roles.seats["P488"]
    assert roles.seats["P3320"].key == "board-member"
    assert "P102" in vocabulary("party").roles.qualifiers
    assert "P102" not in roles.qualifiers


@pytest.mark.parametrize("kind", ["party", "soe", "io"])
def test_generic_titles_are_known_generic_positions(kind: str) -> None:
    known = vocabulary(kind)
    for roles in [known.roles, *(b.roles for b in known.bodies.values())]:
        assert roles.generic.keys() <= generic_positions()


@pytest.mark.parametrize(
    "text",
    [
        "roles: {chair: Chair}\nseats: {P488: chair}\nextra: {}\n",
        "seats: {P488: chair}\n",
        "roles: {chair: Chair}\nbodies: {Q1: {scope: zz, owner: Q2}}\n",
    ],
    ids=["unknown section", "untitled role", "unknown body key"],
)
def test_vocabulary_rejects_malformed_files(
    fresh: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str
) -> None:
    (tmp_path / "roles").mkdir()
    (tmp_path / "roles" / "test.yml").write_text(text)
    monkeypatch.setenv(ENV, str(tmp_path))
    with pytest.raises(ValueError):
        vocabulary("test")
