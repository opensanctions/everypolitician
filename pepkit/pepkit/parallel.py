"""Run independent calls concurrently."""

from collections import deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor

WORKERS = 20


def parallel_map[T, R](
    fn: Callable[[T], R], items: Iterable[T], workers: int = WORKERS
) -> Iterator[R]:
    """Yield `fn(item)` for each item, in input order, from a pool of threads.

    Reach for it when a job sends many cadre writes that don't depend on each
    other, such as one term per body or one record per person: cadre serves
    them concurrently. Writes to the same resource still work but wait on each
    other inside cadre. Handle expected refusals (409, 400) inside `fn` and
    return an outcome; any exception it raises cancels the remaining calls and
    is raised here. Only a bounded number of calls is queued ahead, so `items`
    can be a long iterator.
    """
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending: deque[Future[R]] = deque()
        try:
            for item in items:
                pending.append(pool.submit(fn, item))
                if len(pending) >= 2 * workers:
                    yield pending.popleft().result()
            while pending:
                yield pending.popleft().result()
        finally:
            for future in pending:
                future.cancel()
