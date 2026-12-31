"""Open the cadre client every job writes through."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import urlsplit

from cadet import CadreClient
from cadet.client import DEFAULT_URL


@contextmanager
def connect(*, timeout: float = 30.0) -> Iterator[CadreClient]:
    """Open a cadre client configured from `CADRE_API_URL` and `CADRE_API_TOKEN`.

    Use it wherever a job talks to cadre, so that client setup lives in one
    place. The client can be shared by `parallel_map` workers.
    """
    with CadreClient(timeout=timeout) as client:
        yield client


def refuse_production(reason: str) -> None:
    """Stop a job that would damage production, before it connects.

    Call it first in a job whose source would undo corrections made in cadre.
    Without `CADRE_API_URL` the client writes to production, so that is refused too.
    """
    url = os.environ.get("CADRE_API_URL") or DEFAULT_URL
    if urlsplit(url).hostname == urlsplit(DEFAULT_URL).hostname:
        raise SystemExit(f"Refusing to run against production: {reason}")
