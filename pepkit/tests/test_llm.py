"""Many questions go in, each is answered once, and no answer is paid for twice."""

from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel
from pydantic_ai.exceptions import (
    AgentRunError,
    ModelAuthenticationError,
    ModelHTTPError,
)
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.batch import Batch
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import update

from pepkit import Cache
from pepkit.cache import llm_answer
from pepkit.llm import (
    Answer,
    Choice,
    Failure,
    Inference,
    Pending,
    Question,
    Shortlist,
    Task,
    _digest,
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


class BatchModel(FunctionModel):
    """A model whose batches end when the test says so."""

    ended = False
    problem: ModelHTTPError | None = None

    async def batch_status(self, batch: Batch) -> Batch:
        if self.problem is not None:
            raise self.problem
        found = await super().batch_status(batch)
        return found if self.ended else replace(found, status="in_progress")


@pytest.fixture(autouse=True)
def no_batch_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pepkit.llm.BATCH_WAIT", timedelta(milliseconds=50))


@pytest.fixture
def batches(provider: Provider) -> BatchModel:
    return BatchModel(provider.respond)


def ask(
    cache: Cache, model: BatchModel, question: Question[Length], *, batch: bool = False
) -> Answer[Length] | Failure:
    """Ask in a run of its own."""
    with Inference(cache, model=model, batch=batch) as llm:
        (result,) = llm.ask_all(TASK, [question])
    return result


def test_questions_for_a_batch_share_it(cache: Cache, batches: BatchModel) -> None:
    questions: list[Question[Length]] = [
        Question(str(n), "x" * n) for n in range(1, 50)
    ]
    with Inference(cache, model=batches, batch=True, concurrency=2) as llm:
        results = list(llm.ask_all(TASK, questions))
    assert len({r.batch for r in results if isinstance(r, Pending)}) == 1
    assert len(results) == len(questions)


@pytest.mark.parametrize("batch", [True, False], ids=["batch", "live"])
def test_a_later_run_collects_what_a_batch_answered(
    cache: Cache, provider: Provider, batches: BatchModel, batch: bool
) -> None:
    question: Question[Length] = Question("a", "one")
    first = ask(cache, batches, question, batch=True)
    assert isinstance(first, Pending)
    again = ask(cache, batches, question, batch=batch)
    assert isinstance(again, Pending) and again.batch == first.batch
    batches.ended = True
    for cached in (False, True):
        answer = ask(cache, batches, question, batch=batch)
        assert isinstance(answer, Answer)
        assert (answer.output.size, answer.cached) == (3, cached)
        assert answer.usage["requests"] == 1
    assert provider.prompts == ["one"]
    assert not cache.get_pending([_digest(TASK, batches.model_name, question)])


def test_a_batch_answer_that_fails_its_check_goes_into_another_batch(
    cache: Cache,
) -> None:
    sizes = iter([1, 2])
    batches = BatchModel(Provider(lambda prompt: {"size": next(sizes)}).respond)
    batches.ended = True
    question = Question[Length](
        "a", "one", lambda out: None if out.size > 1 else "Too small."
    )
    first = ask(cache, batches, question, batch=True)
    second = ask(cache, batches, question, batch=True)
    assert isinstance(first, Pending) and isinstance(second, Pending)
    assert first.batch != second.batch
    answer = ask(cache, batches, question, batch=True)
    assert isinstance(answer, Answer) and answer.output.size == 2
    assert answer.usage["requests"] == 2


@pytest.mark.parametrize(
    ("status", "times", "asked"),
    [(500, 5, 1), (401, 1, 1), (404, 1, 2)],
    ids=["unreachable", "refused", "gone"],
)
def test_only_a_batch_that_is_gone_is_given_up(
    cache: Cache,
    provider: Provider,
    batches: BatchModel,
    status: int,
    times: int,
    asked: int,
) -> None:
    question: Question[Length] = Question("a", "one")
    ask(cache, batches, question, batch=True)
    category = ModelAuthenticationError if status == 401 else None
    batches.problem = ModelHTTPError.for_category(
        category, status_code=status, model_name="test"
    )
    for _ in range(times):
        assert isinstance(ask(cache, batches, question), Failure)
    batches.problem = None
    batches.ended = True
    assert isinstance(ask(cache, batches, question), Answer)
    assert len(provider.prompts) == asked
