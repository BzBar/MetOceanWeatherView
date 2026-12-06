"""Lock-protected shared state; the only coupling point between readers and dashboards (SPEC 2.4)."""
from __future__ import annotations

import threading
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any, Optional

from current_adcp import history_values
from history import WeatherHistory
from current_snapshot import CURRENT_HISTORY_SIZE, CurrentSample, CurrentSnapshot
from motion import Cap437Window, MotionDashboardHistory, MotionSnapshot, MotionStatisticsAccumulator
from weather_snapshot import WeatherSnapshot

WAVE_TIDE_HISTORY_SIZE = 360


@dataclass(frozen=True)
class WaveTideSnapshot:
    status: str = "not_started"
    error: Optional[str] = None
    latest_wave: Any = None
    latest_tide: Any = None
    wave_history: tuple = ()
    tide_history: tuple = ()
    last_update_utc: Optional[datetime] = None


@dataclass(frozen=True)
class InputSnapshot:
    connection_status: str
    last_update_utc: Optional[datetime]
    latest_raw_message: Optional[str]
    last_error: Optional[str]
    weather: Optional[WeatherSnapshot]
    last_weather_update_utc: Optional[datetime]
    wave_tide: WaveTideSnapshot
    current: CurrentSnapshot
    motion: MotionSnapshot


class SharedInputModel:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._connection_status = "not_started"
        self._last_update_utc: Optional[datetime] = None
        self._latest_raw_message: Optional[str] = None
        self._last_error: Optional[str] = None
        self._weather: Optional[WeatherSnapshot] = None
        self._last_weather_update_utc: Optional[datetime] = None
        self._version = 0
        self._wave_tide = WaveTideSnapshot()
        self._current = CurrentSnapshot()
        self._motion = MotionSnapshot()
        self._motion_stats = MotionStatisticsAccumulator()
        self._motion_history = MotionDashboardHistory()
        self._cap437 = Cap437Window()
        self.weather_history = WeatherHistory()  # own lock; trend data for the web API (T23)
        self.weather_backfill = None  # demo only: one-shot callable(first_weather) -> older snapshots (T33)

    @property
    def version(self) -> int:
        with self._lock:
            return self._version

    @property
    def raw_message(self) -> Optional[str]:
        with self._lock:
            return self._latest_raw_message

    def snapshot(self) -> InputSnapshot:
        with self._lock:
            return InputSnapshot(
                connection_status=self._connection_status,
                last_update_utc=self._last_update_utc,
                latest_raw_message=self._latest_raw_message,
                last_error=self._last_error,
                weather=self._weather,
                last_weather_update_utc=self._last_weather_update_utc,
                wave_tide=self._wave_tide,
                current=self._current,
                motion=self._motion,
            )

    # --- weather ---
    def set_connection_status(self, status: str) -> None:
        with self._lock:
            self._connection_status = status

    def publish_raw_message(self, msg: str, received_at: datetime) -> None:
        # Wave/Tide also calls this and overwrites weather's raw message/time: known defect F1 (kept).
        with self._lock:
            self._latest_raw_message = msg
            self._last_update_utc = received_at
            self._version += 1

    def publish_weather(self, weather: WeatherSnapshot) -> None:
        with self._lock:
            self._weather = weather
            self._last_weather_update_utc = datetime.now(timezone.utc)
        backfill, self.weather_backfill = self.weather_backfill, None
        for old in backfill(weather) if backfill else ():
            self.weather_history.add(old)
        self.weather_history.add(weather)

    def set_error(self, detail: str) -> None:
        with self._lock:
            self._connection_status = "error"
            self._last_error = detail

    # --- wave / tide ---
    def set_wave_tide_status(self, status: str, error: Optional[str] = None) -> None:
        with self._lock:
            self._wave_tide = replace(self._wave_tide, status=status, error=error)

    def publish_wave_tide(self, record) -> None:
        with self._lock:
            s = self._wave_tide
            if record.kind == "wave":
                s = replace(s, latest_wave=record,
                            wave_history=(s.wave_history + (record,))[-WAVE_TIDE_HISTORY_SIZE:])
            elif record.kind == "tide":
                s = replace(s, latest_tide=record,
                            tide_history=(s.tide_history + (record,))[-WAVE_TIDE_HISTORY_SIZE:])
            else:
                return
            self._wave_tide = replace(s, status="connected", last_update_utc=record.received_at)

    # --- current ---
    def set_current_status(self, status: str, error: Optional[str] = None) -> None:
        with self._lock:
            self._current = replace(self._current, status=status, error=error)

    def publish_current(self, record, display, received_at: datetime) -> None:
        if received_at.tzinfo is None or received_at.utcoffset() is None:
            raise ValueError("received_at must be timezone-aware")
        values = history_values(display)
        with self._lock:
            history = self._current.history
            if values is not None:
                history = (history + ((received_at.timestamp(), *values),))[-CURRENT_HISTORY_SIZE:]
            self._current = replace(self._current, status="connected",
                                    latest=CurrentSample(record, display, received_at),
                                    history=history, last_update_utc=received_at)

    def seed_weather(self, weather: WeatherSnapshot) -> None:
        """Demo only (T33): latest weather without history, so the first tide records get a barometric correction."""
        with self._lock:
            self._weather = weather
            self._last_weather_update_utc = datetime.now(timezone.utc)

    def seed_current_history(self, rows) -> None:
        """Demo only (T33): history rows are (epoch, deepest spd, dir, middle spd, dir, surface spd, dir)."""
        with self._lock:
            self._current = replace(self._current, history=tuple(rows)[-CURRENT_HISTORY_SIZE:])

    # --- motion ---
    def set_motion_status(self, status: str, error: Optional[str] = None) -> None:
        with self._lock:
            self._motion = replace(self._motion, status=status, error=error)

    def publish_motion(self, record) -> None:
        with self._lock:
            m = self._motion
            self._motion_stats.add(record)
            self._motion_history.add(record)
            self._cap437.add(record)
            self._motion = replace(m, status="connected", latest=record,
                                   last_update_utc=record.received_at,
                                   valid_count=m.valid_count + 1,
                                   unsettled_count=m.unsettled_count + (0 if record.settled else 1),
                                   dashboard_history=self._motion_history.points(),
                                   current_window=self._motion_stats.peek(record.received_at),
                                   cap437=self._cap437.snapshot())

    def reject_motion(self) -> None:
        with self._lock:
            self._motion = replace(self._motion, rejected_count=self._motion.rejected_count + 1)

    def take_motion_minute(self, time: datetime):
        """Close the statistics window; never called by the runtime (SPEC 4.4.4 gap)."""
        with self._lock:
            summary = self._motion_stats.take(time)
            self._motion = replace(self._motion, current_window=None, last_minute_summary=summary)
            return summary
