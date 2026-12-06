"""Thread-safe in-memory weather history and 3 h pressure tendency (PHASE3_DESIGN §6)."""
from __future__ import annotations

import threading
from collections import deque
from datetime import timezone
from typing import Optional

TENDENCY_SECONDS = 3 * 3600.0
CLOCK_JUMP_SECONDS = 3600.0


class WeatherHistory:
    def __init__(self, window_seconds: float = 86400, min_interval_seconds: float = 10.0) -> None:
        self._window = window_seconds
        self._interval = min_interval_seconds
        self._rows: deque = deque()
        self._lock = threading.Lock()

    def add(self, w) -> None:
        at = w.observed_at if w.observed_at.tzinfo else w.observed_at.replace(tzinfo=timezone.utc)  # sensor clock is UTC
        epoch = at.timestamp()
        row = (epoch, w.wind_speed_1, w.wind_speed_2, w.wind_gust_1, w.wind_gust_2,
               w.wind_direction_1, w.wind_direction_2, w.pressure, w.temperature, w.humidity, w.rainfall)  # rainfall last: indices stay valid
        with self._lock:
            if self._rows and abs(epoch - self._rows[-1][0]) > CLOCK_JUMP_SECONDS:
                self._rows.clear()  # clock jump (glitch or reset): start over so later samples are not locked out
            if self._rows and epoch < self._rows[-1][0] + self._interval:
                return  # too soon, duplicate or out of order
            self._rows.append(row)
            while self._rows[0][0] < epoch - self._window:
                self._rows.popleft()

    def series(self, window_seconds: float) -> list:
        with self._lock:
            if not self._rows:
                return []
            cutoff = self._rows[-1][0] - window_seconds
            return [r for r in self._rows if r[0] >= cutoff]

    def pressure_tendency(self, now: Optional[float] = None) -> dict:
        """`now` is an epoch on the observation clock; default = newest sample."""
        with self._lock:
            rows = [r for r in self._rows if r[7] is not None]
        building = {"state": "building", "delta_hpa": None, "rapid_fall": False}
        if not rows:
            return building
        now = rows[-1][0] if now is None else now
        # Reference: newest sample at least 3 h old (one sampling interval of tolerance).
        old = [r for r in rows if r[0] <= now - TENDENCY_SECONDS + self._interval]
        if not old or old[-1] is rows[-1]:
            return building
        delta = rows[-1][7] - old[-1][7]
        state = "rising" if delta > 1.0 else "falling" if delta < -1.0 else "steady"
        return {"state": state, "delta_hpa": delta, "rapid_fall": delta <= -3.0}
