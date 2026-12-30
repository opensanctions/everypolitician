"""Ask models many typed questions at once, and never pay for the same one twice."""

import asyncio
import hashlib
import json
import logging
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import timedelta
from queue import SimpleQueue
from threading import Lock, Thread
from types import TracebackType
from typing import Any, Literal, Self

from pydantic import BaseModel, Field, ValidationError
from pydantic_ai import Agent, ModelRetry, PendingModelResponse, RunContext
from pydantic_ai.capabilities import BatchModelRequests
from pydantic_ai.exceptions import (
    AgentRunError,
    ModelAuthenticationError,
    ModelQuotaExceededError,
)
from pydantic_ai.messages import ModelMessage, ModelMessagesTypeAdapter, ModelResponse
from pydantic_ai.models import Model, infer_model
from pydantic_ai.settings import CacheConfig, ModelSettings, merge_model_settings
from pydantic_core import to_jsonable_python
from sqlalchemy import RowMapping

from pepkit.cache import Cache

log = logging.getLogger(__name__)
CONCURRENCY = 20
# How requests are sent, which doesn't shape an answer and so isn't part of its digest.
# Only the instructions are worth caching at the provider: the prompts all differ.
TRANSPORT = ModelSettings(max_retries=5, cache=CacheConfig(messages=False))
# How long a batch that isn't full waits for more questions. They all come at once.
BATCH_WAIT = timedelta(seconds=5)
# These say that a batch couldn't be looked up, not that it holds no answer.
ACCOUNT_ERRORS = (ModelAuthenticationError, ModelQuotaExceededError)

# Says what is wrong with an answer, or None to accept it.
type Check[T] = Callable[[T], str | None]


@dataclass(frozen=True)
class Task[T: BaseModel]:
    """What all questions of one kind share. Changing any of it asks them anew."""

    # Names the task in logs, notes and the cache.
    name: str
    instructions: str
    output: type[T]
    # A pydantic_ai model name, such as `anthropic:claude-sonnet-5-5`.
    model: str
    settings: ModelSettings | None = None
    # Only for answers that depend on more than the question, such as a web search.
    max_age: timedelta | None = None

    @property
    def note(self) -> str:
        """Name the model and prompt version behind an answer, for an audit note."""
        version = hashlib.sha256(self.instructions.encode()).hexdigest()[:8]
        return f"{self.name} {self.model} prompt {version}"


@dataclass(frozen=True)
class Question[T: BaseModel]:
    """One prompt of a task. `id` is the caller's handle for matching the answer."""

    id: str
    prompt: str
    # Applied to cached answers too: one that fails is asked again.
    check: Check[T] | None = None


@dataclass(frozen=True)
class Answer[T: BaseModel]:
    id: str
    output: T
    cached: bool
    # Tokens by kind, as they were spent when the model was asked.
    usage: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Failure:
    """A question the model could not answer. It is not cached, so a re-run asks again."""

    id: str
    error: AgentRunError


@dataclass(frozen=True)
class Pending(Failure):
    """A question that waits in a batch. A later run collects the answer.

    It is a failure so that a caller which can't wait treats it as having no answer.
    """

    batch: str


# What came of asking: an answer with the tokens it cost, the id of the batch that will
# bring one, or an error.
type _Result[T] = tuple[T, dict[str, int]] | str | AgentRunError


@dataclass(frozen=True)
class _Group[T: BaseModel]:
    """The questions that share a digest, and so one answer."""

    questions: list[Question[T]] = field(default_factory=list)

    def problem(self, output: T) -> str | None:
        found = (q.check(output) for q in self.questions if q.check is not None)
        return next((p for p in found if p is not None), None)


class Inference:
    """Put questions to models, reusing every answer the cache holds.

    Open one per run and share it between tasks. `model` stands in for the model of
    every task, which is how tests avoid a provider.

    `batch` sends questions through the provider's batch API, at half the price. They
    are yielded as `Pending`, and asking them again in a later run, with or without
    `batch`, collects the answers. A batch can take up to a day. Use it for many
    questions that no later step of the same run depends on.
    """

    def __init__(
        self,
        cache: Cache,
        *,
        concurrency: int = CONCURRENCY,
        model: Model | None = None,
        batch: bool = False,
    ) -> None:
        self.cache = cache
        self._batch = batch
        self._batching = BatchModelRequests(max_wait=BATCH_WAIT)
        self._override = model
        self._models: dict[str, Model] = {}
        self._concurrency = concurrency
        self._gate = asyncio.Semaphore(concurrency)
        # One event loop for the whole run: the models' connections are bound to it.
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: Thread | None = None
        self._lock = Lock()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        with self._lock:
            loop, thread = self._loop, self._thread
            self._loop = self._thread = None
        if loop is None or thread is None:
            return
        # Calls still in flight belong to a caller that stopped reading.
        asyncio.run_coroutine_threadsafe(_cancel_all(), loop).result()
        loop.call_soon_threadsafe(loop.stop)
        thread.join()
        loop.close()

    def ask[T: BaseModel](self, task: Task[T], question: Question[T]) -> Answer[T]:
        """Ask a single question, raising the error if it fails."""
        (result,) = self.ask_all(task, [question])
        if isinstance(result, Failure):
            raise result.error
        return result

    def ask_all[T: BaseModel](
        self, task: Task[T], questions: Iterable[Question[T]]
    ) -> Iterator[Answer[T] | Failure]:
        """Yield an answer or a failure for each question, in the order they arrive.

        Reach for it whenever a job has several questions that don't depend on each
        other. Answers are cached as they come in, so an interrupted run loses only
        the calls in flight. Errors that no other question would escape, such as a
        missing API key, are raised instead of yielded.
        """
        model = self._override.model_name if self._override else task.model
        groups: dict[str, _Group[T]] = {}
        seen: set[str] = set()
        for question in questions:
            if question.id in seen:
                raise ValueError(f"Two questions share the id {question.id!r}")
            seen.add(question.id)
            group = groups.setdefault(_digest(task, model, question), _Group())
            group.questions.append(question)

        tokens: Counter[str] = Counter()
        cached = failed = 0
        waiting: Counter[str] = Counter()
        for digest, row in self.cache.get_answers(groups, task.max_age).items():
            try:
                output = task.output.model_validate(row["output"])
            except ValidationError:
                continue
            if groups[digest].problem(output) is not None:
                continue
            for question in groups.pop(digest).questions:
                cached += 1
                yield Answer(question.id, output, True, row["usage"])
        if groups:
            log.info("%s: asking %s %d questions", task.name, model, len(groups))
        for digest, result in self._run(task, model, groups):
            if isinstance(result, str):
                waiting[result] += len(groups[digest].questions)
                for question in groups[digest].questions:
                    error = AgentRunError(f"Waiting for batch {result}")
                    yield Pending(question.id, error, result)
                continue
            if isinstance(result, AgentRunError):
                failed += len(groups[digest].questions)
                for question in groups[digest].questions:
                    log.warning("%s: %s failed: %s", task.name, question.id, result)
                    yield Failure(question.id, result)
                continue
            output, usage = result
            tokens.update(usage)
            for question in groups[digest].questions:
                yield Answer(question.id, output, False, usage)
        log.info(
            "%s: %d answered, %d from cache, %d failed; tokens: %s",
            task.name,
            len(seen) - failed - waiting.total(),
            cached,
            failed,
            dict(tokens) or "none",
        )
        if waiting:
            log.info(
                "%s: %d waiting in %d batches; run again to collect: %s",
                task.name,
                waiting.total(),
                len(waiting),
                ", ".join(sorted(waiting)),
            )

    def _run[T: BaseModel](
        self, task: Task[T], model: str, groups: dict[str, _Group[T]]
    ) -> Iterator[tuple[str, _Result[T]]]:
        """Ask one question per digest on the event loop, yielding in this thread."""
        if not groups:
            return
        agent = self._agent(task)
        pending = self.cache.get_pending(groups)
        done: SimpleQueue[tuple[str, _Result[T]] | BaseException] = SimpleQueue()

        async def one(digest: str, group: _Group[T]) -> None:
            row = pending.get(digest)
            batched = self._batch or row is not None
            # Questions for a batch must all be in flight together to share it.
            async with nullcontext() if batched else self._gate:
                try:
                    run = await agent.run(
                        None if row else group.questions[0].prompt,
                        message_history=_history(row) if row else None,
                        deps=group,
                        capabilities=[self._batching] if batched else None,
                    )
                except AgentRunError as exc:
                    if row and not isinstance(exc, ACCOUNT_ERRORS):
                        await asyncio.to_thread(self.cache.drop_pending, digest)
                    done.put((digest, exc))
                    return
                if isinstance(run.output, PendingModelResponse):
                    batch = _batch_id(run.output.response)
                    # A row stays as it was submitted, so that failed checks of its
                    # batch don't add up over many runs until it is given up.
                    if row is None or row["batch"] != batch:
                        await asyncio.to_thread(
                            self.cache.put_pending,
                            digest,
                            task=task.name,
                            model=model,
                            batch=batch,
                            history=to_jsonable_python(run.all_messages()),
                        )
                    done.put((digest, batch))
                    return
                usage = _tokens(run.all_messages())
                await asyncio.to_thread(
                    self.cache.put_answer,
                    digest,
                    task=task.name,
                    model=model,
                    output=run.output.model_dump(mode="json"),
                    usage=usage,
                )
                if row:
                    await asyncio.to_thread(self.cache.drop_pending, digest)
                done.put((digest, (run.output, usage)))

        async def every() -> None:
            try:
                async with asyncio.TaskGroup() as tasks:
                    for digest, group in groups.items():
                        tasks.create_task(one(digest, group))
            except BaseExceptionGroup as exc:
                done.put(exc.exceptions[0])

        running = asyncio.run_coroutine_threadsafe(every(), self._start())
        try:
            for _ in groups:
                item = done.get()
                if isinstance(item, BaseException):
                    raise item
                yield item
        finally:
            # Reached early if the caller stops reading or an error is raised.
            running.cancel()

    def _start(self) -> asyncio.AbstractEventLoop:
        with self._lock:
            if self._loop is None:
                self._gate = asyncio.Semaphore(self._concurrency)
                self._loop = asyncio.new_event_loop()
                self._thread = Thread(
                    target=self._loop.run_forever, name="pepkit-llm", daemon=True
                )
                self._thread.start()
            return self._loop

    def _agent[T: BaseModel](
        self, task: Task[T]
    ) -> Agent[_Group[T], T | PendingModelResponse]:
        model = self._override or self._models.get(task.model)
        if model is None:
            model = self._models[task.model] = infer_model(task.model)
        agent: Agent[_Group[T], T | PendingModelResponse] = Agent(
            model,
            output_type=[task.output, PendingModelResponse],
            deps_type=_Group[T],
            instructions=task.instructions,
            model_settings=merge_model_settings(TRANSPORT, task.settings),
        )

        @agent.output_validator
        def accept(
            ctx: RunContext[_Group[T]], output: T | PendingModelResponse
        ) -> T | PendingModelResponse:
            if isinstance(output, PendingModelResponse):
                return output
            if (problem := ctx.deps.problem(output)) is not None:
                raise ModelRetry(problem)
            return output

        return agent


async def _cancel_all() -> None:
    tasks = asyncio.all_tasks() - {asyncio.current_task()}
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


def _digest[T: BaseModel](task: Task[T], model: str, question: Question[T]) -> str:
    """Identify a question by everything that shapes its answer."""
    parts = [
        model,
        to_jsonable_python(task.settings or {}),
        task.instructions,
        task.output.model_json_schema(),
        question.prompt,
    ]
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def _history(row: RowMapping) -> list[ModelMessage]:
    return ModelMessagesTypeAdapter.validate_python(row["history"])


def _batch_id(response: ModelResponse) -> str:
    details: Mapping[str, Any] = response.provider_details or {}
    return str(details["batch"]["batch"]["id"])


def _tokens(messages: Sequence[ModelMessage]) -> dict[str, int]:
    # Summed over the messages, as an answer from a batch can take several runs. `input`
    # counts all tokens sent, including those read from or written to a cache.
    usages = [m.usage for m in messages if isinstance(m, ModelResponse)]
    counts = {
        "requests": len(usages),
        "input": sum(u.input_tokens for u in usages),
        "output": sum(u.output_tokens for u in usages),
        "cache_read": sum(u.cache_read_tokens for u in usages),
        "cache_write": sum(u.cache_write_tokens for u in usages),
    }
    return {kind: count for kind, count in counts.items() if count}


class Choice(BaseModel):
    """A model's pick from a shortlist."""

    code: str | None = Field(
        description="The code of the chosen candidate, or null when none fits."
    )
    confidence: Literal["low", "medium", "high"]
    reason: str = Field(description="One sentence, citing the words that decide it.")


@dataclass(frozen=True)
class Shortlist:
    """A prompt that describes some candidates, and the codes it offers."""

    id: str
    prompt: str
    codes: Collection[str]


def pick_all(
    llm: Inference, task: Task[Choice], shortlists: Iterable[Shortlist]
) -> Iterator[Answer[Choice] | Failure]:
    """Have a model choose one candidate or none from each shortlist.

    Use it to align or match things that a search has already ranked. The model can
    only answer with a listed code. An empty shortlist gets null without a call.
    """
    questions: list[Question[Choice]] = []
    for shortlist in shortlists:
        if shortlist.codes:
            check = _listed(frozenset(shortlist.codes))
            questions.append(Question(shortlist.id, shortlist.prompt, check))
        else:
            none = Choice(code=None, confidence="high", reason="No candidates.")
            yield Answer(shortlist.id, none, False)
    yield from llm.ask_all(task, questions)


def _listed(codes: frozenset[str]) -> Check[Choice]:
    def check(choice: Choice) -> str | None:
        if choice.code is None or choice.code in codes:
            return None
        return f"{choice.code!r} is not a candidate; pick one or null."

    return check
