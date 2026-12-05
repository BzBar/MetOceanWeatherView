"""Two-minute rolling gust maximum on the record clock (SPEC 4.1.3 step 1)."""
from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta
from typing import Optional

GUST_WINDOW = timedelta(minutes=2)


class GustProcessor:
    """Assumes monotonic observed_at (SPEC 4.1.6)."""

    def __init__(self) -> None:
        self._gusts = (deque(), deque())

    def process(self, observed_at: datetime, gust1: Optional[float],
                gust2: Optional[float]) -> tuple[Optional[float], Optional[float]]:
        cutoff = observed_at - GUST_WINDOW
        result = []
        for window, gust in zip(self._gusts, (gust1, gust2)):
            if gust is not None:
                window.append((observed_at, gust))
            while window and window[0][0] < cutoff:
                window.popleft()
            result.append(max((g for _, g in window), default=None))
        return result[0], result[1]
