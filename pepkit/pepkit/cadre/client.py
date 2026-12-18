"""Open the cadre client every job writes through."""

from collections.abc import Iterator
from contextlib import contextmanager

from cadet import CadreClient

from pepkit.cache import Cache
from pepkit.requests import PacedTransport


@contextmanager
def connect(
    *,
    cache: Cache | None = None,
    interval: float | None = None,
    timeout: float = 30.0,
) -> Iterator[CadreClient]:
    """Open a cadre client configured from `CADRE_API_URL` and `CADRE_API_TOKEN`.

    Use it wherever a job talks to cadre, so that client setup lives in one
    place. The client can be shared by `parallel_map` workers. Pass `interval`
    with a `cache` to space requests across every job sharing that cache, for a
    run that should stay gentle on the server.
    """
    if interval is None:
        with CadreClient(timeout=timeout) as client:
            yield client
        return
    if cache is None:
        raise ValueError("Pacing needs the cache that holds the shared budget")
    transport = PacedTransport(cache, interval)
    with CadreClient(timeout=timeout, transport=transport) as client:
        yield client
