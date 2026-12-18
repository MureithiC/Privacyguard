"""Fixed-window rate limiter. Redis-backed in deployed environments, in-memory otherwise."""

from __future__ import annotations

import threading
import time
from functools import lru_cache

from app.core.config import get_settings
from app.core.errors import RateLimited


class RateLimiter:
    def hit(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        raise NotImplementedError

    def check(self, key: str, limit: int, window_seconds: int, message: str = "Too many requests") -> None:
        allowed, retry_after = self.hit(key, limit, window_seconds)
        if not allowed:
            raise RateLimited(message, details={"retry_after_seconds": retry_after})


class MemoryRateLimiter(RateLimiter):
    def __init__(self):
        self._lock = threading.Lock()
        self._buckets: dict[str, tuple[int, float]] = {}

    def hit(self, key, limit, window_seconds):
        now = time.time()
        with self._lock:
            count, start = self._buckets.get(key, (0, now))
            if now - start >= window_seconds:
                count, start = 0, now
            count += 1
            self._buckets[key] = (count, start)
            return count <= limit, int(window_seconds - (now - start)) + 1

    def reset(self):
        with self._lock:
            self._buckets.clear()


class RedisRateLimiter(RateLimiter):
    def __init__(self, url: str):
        import redis

        self._r = redis.Redis.from_url(url)

    def hit(self, key, limit, window_seconds):
        bucket = f"rl:{key}:{int(time.time() // window_seconds)}"
        pipe = self._r.pipeline()
        pipe.incr(bucket)
        pipe.expire(bucket, window_seconds)
        count, _ = pipe.execute()
        return int(count) <= limit, window_seconds - int(time.time() % window_seconds)


@lru_cache
def get_rate_limiter() -> RateLimiter:
    url = get_settings().redis_url
    return RedisRateLimiter(url) if url else MemoryRateLimiter()
