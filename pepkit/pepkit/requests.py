"""Pace requests to public services across all jobs sharing a cache."""

import logging
import random
import time
from collections.abc import Callable
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlsplit

from httpx2 import (
    BaseTransport,
    Client,
    HTTPTransport,
    Request,
    Response,
    TimeoutException,
    TransportError,
)

from pepkit.cache import MAX_WAIT, Cache, RateLimited

log = logging.getLogger(__name__)
USER_AGENT = "EveryPolitician/pepkit (https://everypolitician.org)"


class QueryTimeout(RuntimeError):
    """A query can be retried with fewer input items."""


def retry_after(value: str) -> float:
    if value.isdigit():
        return float(value)
    try:
        return max(0, parsedate_to_datetime(value).timestamp() - time.time())
    except (ValueError, OverflowError, TypeError):
        return 0


class PacedTransport(BaseTransport):
    """Share a host budget with other jobs using a synchronous API client."""

    def __init__(
        self, cache: Cache, interval: float, transport: BaseTransport | None = None
    ) -> None:
        self.cache = cache
        self.interval = interval
        self.transport = transport or HTTPTransport()

    def close(self) -> None:
        self.transport.close()

    def handle_request(self, request: Request) -> Response:
        host = request.url.host
        for attempt in range(4):
            self.cache.wait(host, self.interval)
            response = self.transport.handle_request(request)
            if response.status_code != 429:
                return response
            wait = retry_after(response.headers.get("Retry-After", "")) or 60
            self.cache.defer(host, wait)
            if (
                attempt == 3
                or wait > MAX_WAIT
                or request.method not in ("GET", "PATCH")
            ):
                return response
            response.close()
            log.warning("%s rate limited, waiting %.1fs", host, wait)
        raise AssertionError("unreachable")


class _Later(RuntimeError):
    """The service answered, but asks for the request to be repeated after a pause."""

    def __init__(self, message: str, seconds: float) -> None:
        super().__init__(message)
        self.seconds = seconds


def _budget(host: str) -> tuple[str, float]:
    """Name the shared budget a host draws on, and the seconds between its requests."""
    # Wikimedia limits a client across all its wikis, not per language edition.
    if host == "www.wikidata.org" or host.endswith(".wikipedia.org"):
        return "wikimedia.org", 0.5
    return host, {"qlever.dev": 15.0}.get(host, 1.0)


def fetch[T](
    cache: Cache,
    http: Client,
    url: str,
    parse: Callable[[Response], T],
    *,
    params: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
    follow_redirects: bool = False,
    sparql: bool = False,
) -> T:
    """Read a URL within its host's shared budget, retrying what may pass.

    A `parse` that raises a value, type, key or runtime error counts as a failed
    attempt, for services that report trouble inside a successful response. Other
    client errors, such as a 404, are raised at once as `HTTPStatusError`.
    """
    host = urlsplit(url).netloc
    budget, interval = _budget(host)
    headers = {"User-Agent": USER_AGENT, **(headers or {})}
    for attempt in range(4):
        cache.wait(budget, interval)
        wait = 0.0
        try:
            response = http.get(
                url, params=params, headers=headers, follow_redirects=follow_redirects
            )
            wait = retry_after(response.headers.get("Retry-After", ""))
            if response.status_code == 429:
                wait = max(wait, 10 * 2**attempt)
            if sparql and (
                response.status_code in (408, 504)
                or (response.status_code == 500 and "timeout" in response.text.lower())
            ):
                raise QueryTimeout(f"{host} timed out")
            if response.status_code == 429 or response.status_code >= 500:
                raise RuntimeError(f"{host} returned HTTP {response.status_code}")
            response.raise_for_status()
            if (
                sparql
                and "timeout" in response.text[:100].lower()
                and not response.text.lstrip().startswith("{")
            ):
                raise QueryTimeout(f"{host} timed out")
            return parse(response)
        except (TransportError, TypeError, ValueError, KeyError, RuntimeError) as exc:
            if isinstance(exc, _Later):
                wait = max(exc.seconds, wait)
            if wait:
                cache.defer(budget, wait)
                if wait > MAX_WAIT:
                    raise RateLimited(f"{host} deferred for {wait:.0f}s") from exc
            if attempt == 3:
                if sparql and isinstance(exc, TimeoutException):
                    raise QueryTimeout(f"{host} timed out") from exc
                raise
            delay = max(wait, 2 ** (attempt + 1) + random.random())
            log.warning("%s: %s, retrying in %.1fs", host, exc, delay)
            time.sleep(delay)
    raise AssertionError("unreachable")


def request[T](
    cache: Cache,
    http: Client,
    url: str,
    params: dict[str, str],
    parse: Callable[[dict[str, Any]], T],
    *,
    headers: dict[str, str] | None = None,
    sparql: bool = False,
) -> T:
    """Read a JSON object from an API; `fetch` says how it is paced and retried."""

    def decode(response: Response) -> T:
        result = response.json()
        if not isinstance(result, dict):
            raise TypeError(f"Invalid JSON object from {urlsplit(url).netloc}")
        if result.get("error", {}).get("code") == "maxlag":
            raise _Later("Wikidata maxlag", 5)
        return parse(result)

    if sparql:
        headers = {"Accept": "application/sparql-results+json", **(headers or {})}
    return fetch(
        cache, http, url, decode, params=params, headers=headers, sparql=sparql
    )
