"""Pace Wikidata requests across all jobs sharing a cache."""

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


def request[T](
    cache: Cache,
    http: Client,
    url: str,
    params: dict[str, str],
    parse: Callable[[dict[str, Any]], T],
    *,
    sparql: bool = False,
) -> T:
    host = urlsplit(url).netloc
    interval = {"www.wikidata.org": 0.5, "qlever.dev": 15.0}.get(host, 1.0)
    headers = {"User-Agent": USER_AGENT}
    if sparql:
        headers["Accept"] = "application/sparql-results+json"
    for attempt in range(4):
        cache.wait(host, interval)
        wait = 0.0
        try:
            response = http.get(url, params=params, headers=headers)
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
            result = response.json()
            if not isinstance(result, dict):
                raise TypeError(f"Invalid JSON object from {host}")
            if result.get("error", {}).get("code") == "maxlag":
                wait = max(5, wait)
                raise RuntimeError("Wikidata maxlag")
            return parse(result)
        except (TransportError, TypeError, ValueError, KeyError, RuntimeError) as exc:
            if wait:
                cache.defer(host, wait)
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
