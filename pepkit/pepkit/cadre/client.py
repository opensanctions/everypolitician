"""Open the cadre client every job writes through."""

from collections.abc import Iterator
from contextlib import contextmanager

from cadet import CadreClient


@contextmanager
def connect(*, timeout: float = 30.0) -> Iterator[CadreClient]:
    """Open a cadre client configured from `CADRE_API_URL` and `CADRE_API_TOKEN`.

    Use it wherever a job talks to cadre, so that client setup lives in one
    place. The client can be shared by `parallel_map` workers.
    """
    with CadreClient(timeout=timeout) as client:
        yield client
