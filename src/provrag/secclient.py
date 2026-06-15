"""Hardened client for the SEC EDGAR public data API.

Design goals (so importing from EDGAR is safe and reproducible):
  * Rate limiting  - SEC permits <=10 req/s; we space request *starts* with a
    thread-safe limiter so a thread pool overlaps latency without exceeding it.
  * Retry/backoff  - exponential backoff + jitter on 429/5xx/network errors,
    honoring a Retry-After header when present. 404 is a normal "not reported"
    answer, not an error.
  * Testability    - the HTTP transport is injectable, and sleep/jitter are
    injectable, so the whole retry machine is unit-tested with no network.
  * Concurrency    - get_many() fetches a batch via a bounded thread pool.

Async note: EDGAR's 10 req/s ceiling is the bottleneck, so asyncio would add a
dependency and complexity for no throughput gain over a rate-limited pool.
"""
from __future__ import annotations

import gzip
import json
import random
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
DEFAULT_UA = "ProvRAG-academic-research contact@example.org"


class SECError(RuntimeError):
    """Non-retryable HTTP error, or retries exhausted."""

    def __init__(self, message: str, status: int | None = None, url: str | None = None):
        super().__init__(message)
        self.status = status
        self.url = url


@dataclass
class Response:
    status: int          # 0 means a transport/network error (retryable)
    body: bytes
    headers: dict


def _decode_body(body: bytes, headers) -> bytes:
    enc = (headers.get("Content-Encoding") or "").lower() if headers else ""
    if "gzip" in enc:
        return gzip.decompress(body)
    if "deflate" in enc:
        return zlib.decompress(body)
    return body


def _urllib_transport(url: str, user_agent: str, timeout: float) -> Response:
    req = Request(url, headers={"User-Agent": user_agent})
    try:
        with urlopen(req, timeout=timeout) as r:
            return Response(r.status, _decode_body(r.read(), r.headers), dict(r.headers))
    except HTTPError as e:                      # 4xx / 5xx
        try:
            body = e.read()
        except Exception:
            body = b""
        return Response(e.code, body, dict(e.headers or {}))
    except (URLError, TimeoutError, ConnectionError, OSError):
        return Response(0, b"", {})             # treat as retryable


class SECClient:
    def __init__(
        self,
        user_agent: str = DEFAULT_UA,
        max_per_sec: float = 6.0,
        max_retries: int = 4,
        backoff_base: float = 0.5,
        backoff_cap: float = 30.0,
        timeout: float = 30.0,
        max_workers: int = 8,
        transport=None,
        sleeper=time.sleep,
        rng=random.random,
    ):
        self.user_agent = user_agent
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.backoff_cap = backoff_cap
        self.timeout = timeout
        self.max_workers = max_workers
        self._transport = transport or (
            lambda url: _urllib_transport(url, self.user_agent, self.timeout)
        )
        self._sleep = sleeper
        self._rng = rng
        self._limiter = _RateLimiter(max_per_sec, sleeper)

    # -- core: hardened single GET ----------------------------------------
    def get(self, url: str) -> bytes | None:
        """Return body bytes, or None for 404. Raises SECError otherwise."""
        last_status = None
        for attempt in range(self.max_retries + 1):
            self._limiter.acquire()
            resp = self._transport(url)
            last_status = resp.status
            if resp.status == 200:
                return resp.body
            if resp.status == 404:
                return None
            if resp.status in RETRY_STATUSES or resp.status == 0:
                if attempt < self.max_retries:
                    self._sleep(self._delay(attempt, resp))
                    continue
                break
            raise SECError(f"HTTP {resp.status} for {url}", resp.status, url)
        raise SECError(
            f"retries exhausted ({self.max_retries}) for {url}", last_status, url
        )

    def get_json(self, url: str) -> dict | None:
        body = self.get(url)
        if body is None:
            return None
        try:
            return json.loads(body)
        except json.JSONDecodeError as e:
            raise SECError(f"invalid JSON from {url}: {e}", 200, url) from e

    # -- concurrent batch --------------------------------------------------
    def get_many(self, urls) -> dict:
        """Fetch many URLs concurrently. Returns {url: bytes|None}. Per-URL
        SECErrors are captured as the value (an Exception) rather than aborting
        the whole batch."""
        out: dict = {}

        def _one(u):
            try:
                return u, self.get(u)
            except SECError as e:
                return u, e

        workers = max(1, min(self.max_workers, len(urls) or 1))
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for u, res in ex.map(_one, urls):
                out[u] = res
        return out

    # -- backoff schedule --------------------------------------------------
    def _delay(self, attempt: int, resp: Response) -> float:
        retry_after = resp.headers.get("Retry-After") if resp.headers else None
        if retry_after:
            try:
                return min(float(retry_after), self.backoff_cap)
            except ValueError:
                pass
        expo = min(self.backoff_base * (2 ** attempt), self.backoff_cap)
        return expo + self._rng() * self.backoff_base   # full-ish jitter


class _RateLimiter:
    """Thread-safe spacing of request *starts* to <= max_per_sec."""

    def __init__(self, max_per_sec: float, sleeper=time.sleep):
        self._interval = 1.0 / max_per_sec if max_per_sec > 0 else 0.0
        self._sleep = sleeper
        self._lock = threading.Lock()
        self._next = 0.0

    def acquire(self) -> None:
        if self._interval <= 0:
            return
        with self._lock:
            now = time.monotonic()
            wait = self._next - now
            if wait > 0:
                self._sleep(wait)
                now = time.monotonic()
            self._next = max(now, self._next) + self._interval
