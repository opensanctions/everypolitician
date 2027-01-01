"""What cadre holds gets a type only if that is certain, bodies before positions."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from cadet import CadreClient
from httpx2 import MockTransport
from pydantic_ai.models.function import FunctionModel

from pepkit import Cache
from pepkit.llm import Inference
from pepkit.resolve import Aligner
from tests.resolve.test_resolve import Cadre, Models, choice


@pytest.fixture
def server() -> Cadre:
    return Cadre()


@pytest.fixture
def models(tmp_path: Path) -> Models:
    return Models(tmp_path)


@pytest.fixture
def aligner(server: Cadre, models: Models) -> Iterator[Aligner]:
    with (
        CadreClient("http://cadre", "t", transport=MockTransport(server)) as client,
        Cache(f"sqlite:///{models.path / 'cache.db'}") as cache,
        Inference(cache, concurrency=1, model=FunctionModel(models.respond)) as llm,
    ):
        yield Aligner(client, llm, "test")


@pytest.mark.parametrize(
    "code, confidence, certain",
    [
        ("agency.head", "high", "agency.head"),
        ("agency.head", "medium", None),
        (None, "high", None),
        ("agency.boss", "high", None),
    ],
    ids=["certain", "doubt", "none-fits", "not-in-cadre"],
)
def test_only_a_certain_type_that_cadre_has_is_used(
    aligner: Aligner,
    server: Cadre,
    models: Models,
    code: str | None,
    confidence: str,
    certain: str | None,
) -> None:
    director = server.add("positions", "Director")
    models.place = choice(code, confidence)
    (found,) = aligner.align("positions", [director])
    assert (found.thing.id, found.certain) == (director, certain)


def test_the_type_found_for_a_body_is_shown_with_its_positions(
    aligner: Aligner, server: Cadre, models: Models
) -> None:
    fund = server.add("bodies", "Fund")
    chair = server.add("positions", "Chair", body_id=fund)
    models.place = choice("agency")
    list(aligner.align("bodies", [fund]))
    models.place = choice("agency.head")
    list(aligner.align("positions", [chair]))
    assert "Body: Fund | type: agency" in models.prompts[-1]


def test_a_type_that_is_stored_already_is_not_given_away(
    aligner: Aligner, server: Cadre, models: Models
) -> None:
    known = server.add("positions", "Director", position_type_code="agency.head")
    models.place = choice("honour")
    (found,) = aligner.align("positions", [known])
    assert "agency.head" not in models.prompts[-1]
    assert found.thing.type_code == "agency.head"


def test_evidence_of_the_caller_reaches_the_model(
    aligner: Aligner, server: Cadre, models: Models
) -> None:
    firm = server.add("bodies", "Firm")
    models.place = choice("agency")
    list(aligner.align("bodies", [firm], {str(firm): ["owned by: Germany"]}))
    assert models.prompts[-1].endswith("owned by: Germany")
