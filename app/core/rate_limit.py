import time
from collections import defaultdict, deque
from fastapi import HTTPException, Request, status
from app.core.config import get_settings


class InMemoryRateLimiter:
    """Sliding-window per-client rate limiter for public API endpoints.

    Note: Replace with Redis-backed limiter when deploying multiple API replicas.
    """

    def __init__(self, requests_per_minute: int = 60) -> None:
        self.requests_per_minute = requests_per_minute
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        window_start = now - 60.0
        bucket = self._buckets[key]
        while bucket and bucket[0] < window_start:
            bucket.popleft()
        if len(bucket) >= self.requests_per_minute:
            retry_after = max(1, int(60.0 - (now - bucket[0])))
            return False, retry_after
        bucket.append(now)
        return True, 0


_limiter: InMemoryRateLimiter | None = None


def get_rate_limiter() -> InMemoryRateLimiter:
    global _limiter
    if _limiter is None:
        _limiter = InMemoryRateLimiter(get_settings().RATE_LIMIT_REQUESTS_PER_MINUTE)
    return _limiter


def reset_rate_limiter() -> None:
    global _limiter
    _limiter = None


def enforce_rate_limit(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    allowed, retry_after = get_rate_limiter().check(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please retry shortly.",
            headers={"Retry-After": str(retry_after)},
        )
