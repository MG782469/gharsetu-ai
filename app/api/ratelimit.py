"""Per-key sliding one-minute window, in memory (one instance is enough for the demo)."""
from __future__ import annotations

import math
import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, per_min: int, clock=time.monotonic):
        self.per_min, self._clock = per_min, clock
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        return self.retry_after(key) == 0

    def retry_after(self, key: str) -> int:
        """Atomically charge a request or return whole seconds until a slot opens."""
        now = self._clock()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] >= 60:
                q.popleft()
            if len(q) >= self.per_min:
                return max(1, math.ceil(60 - (now - q[0]))) if q else 60
            q.append(now)
            return 0
