"""Small in-process token-bucket limiter for costly tools and AI calls."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, default_per_minute: int = 60) -> None:
        self.default_per_minute = max(1, default_per_minute)
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._limits: dict[str, int] = {}
        self._lock = threading.Lock()

    def set_limit(self, key: str, per_minute: int) -> None:
        with self._lock:
            self._limits[key] = max(1, per_minute)

    def allow(self, key: str = 'default', cost: int = 1) -> bool:
        limit = self._limits.get(key, self.default_per_minute)
        now = time.monotonic()
        with self._lock:
            bucket = self._events[key]
            while bucket and now - bucket[0] > 60:
                bucket.popleft()
            if len(bucket) + cost > limit:
                return False
            for _ in range(cost):
                bucket.append(now)
            return True

    def retry_after(self, key: str = 'default') -> float:
        with self._lock:
            bucket = self._events.get(key)
            if not bucket:
                return 0.0
            return max(0.0, 60 - (time.monotonic() - bucket[0]))
