"""Polite HTTP fetching: own User-Agent, robots.txt gate, rate limit, retries."""

from __future__ import annotations

import asyncio
import time
from urllib.robotparser import RobotFileParser

import httpx
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from . import config


class FetchError(Exception):
    """A page could not be fetched."""


class RobotsDisallowed(FetchError):
    """robots.txt forbids fetching this URL for our User-Agent."""


class _Retryable(Exception):
    pass


class RateLimiter:
    """Spaces requests at least 1/rps seconds apart across all tasks."""

    def __init__(self, rps: float):
        self._interval = 1.0 / rps
        self._lock = asyncio.Lock()
        self._next = 0.0

    async def wait(self) -> None:
        async with self._lock:
            delay = self._next - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
            self._next = max(time.monotonic(), self._next) + self._interval


class Fetcher:
    def __init__(
        self,
        rps: float = config.REQUESTS_PER_SECOND,
        user_agent: str = config.USER_AGENT,
        client: httpx.AsyncClient | None = None,
    ):
        self._client = client or httpx.AsyncClient(
            headers={"User-Agent": user_agent, "Accept-Encoding": "gzip"},
            follow_redirects=True,
        )
        self._user_agent = user_agent
        self._limiter = RateLimiter(rps)
        self._robots: RobotFileParser | None = None
        self._robots_lock = asyncio.Lock()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _load_robots(self) -> RobotFileParser:
        async with self._robots_lock:
            if self._robots is None:
                parser = RobotFileParser()
                try:
                    resp = await self._request(config.ROBOTS_URL, config.REQUEST_TIMEOUT)
                    parser.parse(resp.text.splitlines())
                except FetchError:
                    # No readable robots.txt: refuse rather than guess.
                    parser.parse(["User-agent: *", "Disallow: /"])
                self._robots = parser
            return self._robots

    async def _request(self, url: str, timeout: float) -> httpx.Response:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=1, max=8),
            retry=retry_if_exception_type(_Retryable),
            reraise=True,
        ):
            with attempt:
                await self._limiter.wait()
                try:
                    resp = await self._client.get(url, timeout=timeout)
                except httpx.TransportError as exc:
                    raise _Retryable(str(exc)) from exc
                if resp.status_code == 429 or resp.status_code >= 500:
                    raise _Retryable(f"HTTP {resp.status_code}")
                if resp.status_code >= 400:
                    raise FetchError(f"HTTP {resp.status_code} for {url}")
                return resp
        raise FetchError(f"unreachable: {url}")  # pragma: no cover

    async def get(self, url: str, timeout: float = config.REQUEST_TIMEOUT) -> httpx.Response:
        if url != config.ROBOTS_URL:
            robots = await self._load_robots()
            if not robots.can_fetch(self._user_agent, url):
                raise RobotsDisallowed(f"robots.txt disallows {url}")
        try:
            return await self._request(url, timeout)
        except _Retryable as exc:
            raise FetchError(f"giving up on {url}: {exc}") from exc

    async def get_bytes(self, url: str, timeout: float = config.REQUEST_TIMEOUT) -> bytes:
        return (await self.get(url, timeout)).content

    async def get_text(self, url: str, timeout: float = config.REQUEST_TIMEOUT) -> str:
        return (await self.get(url, timeout)).text
