"""Many questions go in, each is answered once, and no answer is paid for twice."""

from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel
from pydantic_ai.exceptions import AgentRunError, ModelHTTPError
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import update

from pepkit import Cache
from pepkit.cache import llm_answer
from pepkit.llm import (
    Answer,
    Choice,
    Failure,
    Inference,
    Question,
    Shortlist,
    Task,
    pick_all,
)


class Length(BaseModel):
    size: int


class Longer(Length):
    unit: str = "letters"


TASK = Task("measure", "Count the letters.", Length, "test:model")


class Provider:
    """A model that records the prompts it is asked and answers with `reply`."""

    def __init__(self, reply: Callable[[str], dict[str, Any]]) -> None:
        self.reply = reply
        self.prompts: list[str] = []
        self.model = FunctionModel(self.respond)

    async def respond(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> ModelResponse:
        first = messages[0]
        assert isinstance(first, ModelRequest)
        prompt = next(p for p in first.parts if isinstance(p, UserPromptPart)).content
        assert isinstance(prompt, str)
        self.prompts.append(prompt)
        args = self.reply(prompt)
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, args)])


@pytest.fixture
def cache(tmp_path: Path) -> Iterator[Cache]:
    with Cache(f"sqlite:///{tmp_path / 'cache.db'}") as cache:
        yield cache


@pytest.fixture
def provider() -> Provider:
    return Provider(lambda prompt: {"size": len(prompt)})


def test_each_distinct_question_is_asked_once(cache: Cache, provider: Provider) -> None:
    questions: list[Question[Length]] = [
        Question("a", "one"),
        Question("b", "three"),
        Question("c", "one"),
    ]
    for cached in (False, True):
        with Inference(cache, model=provider.model) as llm:
            answers = {a.id: a for a in llm.ask_all(TASK, questions)}
        sizes = {k: a.output.size for k, a in answers.items() if isinstance(a, Answer)}
        assert sizes == {"a": 3, "b": 5, "c": 3}
        assert all(
            isinstance(a, Answer) and a.cached == cached for a in answers.values()
        )
    assert sorted(provider.prompts) == ["one", "three"]


@pytest.mark.parametrize(
    "task",
    [
        replace(TASK, instructions="Count the vowels."),
        replace(TASK, output=Longer),
        replace(TASK, settings={"temperature": 0.0}),
    ],
    ids=["instructions", "output", "settings"],
)
def test_a_changed_task_is_asked_anew(
    cache: Cache, provider: Provider, task: Task[Length]
) -> None:
    with Inference(cache, model=provider.model) as llm:
        llm.ask(TASK, Question("a", "one"))
        assert not llm.ask(task, Question("a", "one")).cached


def test_answers_expire_only_where_the_task_says_so(
    cache: Cache, provider: Provider
) -> None:
    with Inference(cache, model=provider.model) as llm:
        llm.ask(TASK, Question("a", "one"))
        with cache.engine.begin() as conn:
            old = datetime.now(UTC) - timedelta(days=400)
            conn.execute(update(llm_answer).values(answered_at=old))
        assert llm.ask(TASK, Question("a", "one")).cached
        brief = replace(TASK, max_age=timedelta(days=7))
        assert not llm.ask(brief, Question("a", "one")).cached


def test_an_answer_that_fails_its_check_is_asked_again(cache: Cache) -> None:
    sizes = iter([1, 2, 3])
    provider = Provider(lambda prompt: {"size": next(sizes)})

    def at_least(size: int) -> Callable[[Length], str | None]:
        return lambda out: None if out.size >= size else "Too small."

    with Inference(cache, model=provider.model) as llm:
        # The model is told, and corrects itself.
        assert llm.ask(TASK, Question("a", "one", at_least(2))).output.size == 2
        # The cached answer no longer passes a stricter check.
        assert llm.ask(TASK, Question("a", "one", at_least(3))).output.size == 3


def test_a_failed_question_leaves_the_others_answered(cache: Cache) -> None:
    broken = True

    def reply(prompt: str) -> dict[str, Any]:
        if prompt == "bad" and broken:
            raise ModelHTTPError(500, "test")
        return {"size": len(prompt)}

    questions: list[Question[Length]] = [Question("a", "good"), Question("b", "bad")]
    with Inference(cache, model=Provider(reply).model) as llm:
        results = {r.id: r for r in llm.ask_all(TASK, questions)}
        assert isinstance(results["a"], Answer)
        assert isinstance(results["b"], Failure)
        with pytest.raises(AgentRunError):
            llm.ask(TASK, questions[1])
        broken = False
        assert not llm.ask(TASK, questions[1]).cached


def test_errors_in_the_job_are_raised(cache: Cache, provider: Provider) -> None:
    def check(out: Length) -> str | None:
        raise LookupError("bug")

    with Inference(cache, model=provider.model) as llm:
        with pytest.raises(LookupError, match="bug"):
            llm.ask(TASK, Question("a", "one", check))
        with pytest.raises(ValueError, match="share the id"):
            list(llm.ask_all(TASK, [Question("a", "one"), Question("a", "two")]))


def test_answers_survive_a_caller_that_stops_reading(
    cache: Cache, provider: Provider
) -> None:
    questions: list[Question[Length]] = [
        Question(str(n), "x" * n) for n in range(1, 50)
    ]
    with Inference(cache, model=provider.model, concurrency=2) as llm:
        first = next(iter(llm.ask_all(TASK, questions)))
    with Inference(cache, model=provider.model) as llm:
        again = {a.id: a for a in llm.ask_all(TASK, questions)}
    assert len(again) == len(questions)
    kept = again[first.id]
    assert isinstance(kept, Answer) and kept.cached


def test_a_pick_is_a_listed_code_or_none(cache: Cache) -> None:
    codes = iter(["c", "b"])
    provider = Provider(
        lambda prompt: {"code": next(codes), "confidence": "high", "reason": "x"}
    )
    task = Task("choose", "Pick one.", Choice, "test:model")
    shortlists = [Shortlist("some", "a or b", ["a", "b"]), Shortlist("empty", "", [])]
    with Inference(cache, model=provider.model) as llm:
        picks = {a.id: a for a in pick_all(llm, task, shortlists)}
    found = {k: a.output.code for k, a in picks.items() if isinstance(a, Answer)}
    assert found == {"some": "b", "empty": None}
    assert provider.prompts == ["a or b", "a or b"]
