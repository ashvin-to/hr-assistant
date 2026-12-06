"""Basic per-user sliding-window rate limiter (single process, in-memory).

Chat throttling per authenticated employee. This is a demo-grade control —
a multi-instance deployment would need a shared store (e.g. Redis),
a documented residual limitation.
"""

import threading
import time
from collections import deque


class RateLimiter:
    def __init__(self, limit_per_window: int = 60, window_seconds: float = 60.0) -> None:
        self._limit = limit_per_window
        self._window = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: int | str, now: float | None = None) -> float | None:
        """Record a hit for `key` (employee id, IP, or IP+email composite).

        Return None if allowed, else seconds until a slot frees.
        """
        current = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits.setdefault(str(key), deque())
            cutoff = current - self._window
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self._limit:
                return max(0.0, self._window - (current - hits[0]))
            hits.append(current)
            return None
