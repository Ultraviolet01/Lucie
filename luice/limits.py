"""Per-person limits, so one person can't use up the shared free-tier model quota."""
from __future__ import annotations

from collections import deque


class RateLimiter:
    """At most `per_minute` messages in any minute and `per_day` in any day. A value of 0 means no limit."""

    def __init__(self, per_minute: int, per_day: int):
        self.per_minute, self.per_day = per_minute, per_day
        self._hits: dict[str, deque[float]] = {}

    def allow(self, who: str, now: float) -> bool:
        hits = self._hits.setdefault(who, deque())
        while hits and now - hits[0] >= 86400:
            hits.popleft()
        last_minute = sum(1 for t in hits if now - t < 60)
        if (self.per_minute and last_minute >= self.per_minute) or (self.per_day and len(hits) >= self.per_day):
            return False
        hits.append(now)
        if len(self._hits) > 5000:  # forget people who haven't written for a day
            for key in [k for k, v in self._hits.items() if not v or now - v[-1] >= 86400]:
                del self._hits[key]
        return True
