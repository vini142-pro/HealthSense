"""Simple in-memory sliding-window rate limiter middleware/dependency."""

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request, status

from app.config import get_settings


class SlidingWindowRateLimiter:
    """Thread-safe per-client sliding-window rate limiter."""

    def __init__(self, max_requests: int, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._requests: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str) -> None:
        """Record a request for `key` and raise 429 if limit is exceeded."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._requests[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please wait a moment and try again.",
                )
            bucket.append(now)

    def reset(self) -> None:
        """Clear recorded request history (useful in tests)."""
        with self._lock:
            self._requests.clear()


_rate_limiter = SlidingWindowRateLimiter(max_requests=get_settings().rate_limit_per_minute)


def get_rate_limiter() -> SlidingWindowRateLimiter:
    """Return global rate limiter instance."""
    return _rate_limiter


async def enforce_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing per-IP rate limiting."""
    settings = get_settings()
    limiter = get_rate_limiter()
    limiter.max_requests = settings.rate_limit_per_minute
    client_host = request.client.host if request.client else "unknown"
    limiter.check(client_host)
