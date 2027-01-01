"""A position gets an English name from whatever its source has."""

from pathlib import Path

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from pepkit import Cache
from pepkit.llm import Answer, Inference
from pepkit.naming import Fragments, name_positions


@pytest.mark.parametrize(
    "position, prompt",
    [
        (
            Fragments(
                id="a",
                titles=("Director",),
                generic=True,
                body=("Bank", "Банк"),
                territory="Bulgaria",
                details=("Description of the body: lender",),
            ),
            """Kind of role: Director
Body: Bank
Body is also named: Банк
Territory: Bulgaria
Description of the body: lender""",
        ),
        (
            Fragments(id="a", titles=("директор на Банк",)),
            "Title: директор на Банк",
        ),
    ],
    ids=["role-and-body", "foreign-title"],
)
def test_a_name_in_another_script_is_asked_again(
    tmp_path: Path, position: Fragments, prompt: str
) -> None:
    names = iter(["Director of Банк", "Director of Bank"])
    asked = []

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        asked.append(getattr(messages[0].parts[-1], "content", ""))
        answer = {"name": next(names), "basis": "source", "reason": "r"}
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, answer)])

    with (
        Cache(f"sqlite:///{tmp_path / 'cache.db'}") as cache,
        Inference(cache, model=FunctionModel(respond)) as llm,
    ):
        (answer,) = name_positions(llm, "test", [position])
    assert isinstance(answer, Answer) and answer.output.name == "Director of Bank"
    assert asked == [prompt, prompt]
