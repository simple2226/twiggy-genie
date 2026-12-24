"""A small in-memory rate limit. It is enough because one instance serves all requests."""

import math
import time
from collections import deque
from typing import Final

from fastapi import Request

from twiggy.contracts.errors import ErrorBody, ErrorCode

WINDOW_SECONDS: Final = 60
MAXIMUM_TRACKED_CLIENTS: Final = 10_000


class RateLimitExceeded(Exception):
    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__("Too many requests")
        self.retry_after_seconds = retry_after_seconds
        self.body = ErrorBody(
            code=ErrorCode.RATE_LIMITED,
            message="Too many requests came from this address in the last minute.",
            next_step=f"Wait {retry_after_seconds} seconds, then try again.",
        )


class RateLimiter:
    def __init__(self, maximum_requests: int) -> None:
        self._maximum_requests = maximum_requests
        self._requests_by_client: dict[str, deque[float]] = {}

    async def check(self, request: Request) -> None:
        """A FastAPI dependency. It runs even when the body turns out to be invalid."""
        wait = self.seconds_to_wait(client_address(request))
        if wait:
            raise RateLimitExceeded(wait)

    def seconds_to_wait(self, client: str) -> int:
        """Record a request and return 0, or return how long the client has to wait."""
        now = time.monotonic()
        window_start = now - WINDOW_SECONDS
        if len(self._requests_by_client) >= MAXIMUM_TRACKED_CLIENTS:
            self._forget_idle_clients(window_start)
        requests = self._requests_by_client.setdefault(client, deque())
        while requests and requests[0] <= window_start:
            requests.popleft()
        if len(requests) >= self._maximum_requests:
            return max(1, math.ceil(requests[0] - window_start))
        requests.append(now)
        return 0

    def _forget_idle_clients(self, window_start: float) -> None:
        self._requests_by_client = {
            client: requests
            for client, requests in self._requests_by_client.items()
            if requests and requests[-1] > window_start
        }


def client_address(request: Request) -> str:
    """The caller's address. Render sits behind Cloudflare, which sets this header itself."""
    forwarded = request.headers.get("cf-connecting-ip")
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"
