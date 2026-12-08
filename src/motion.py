"""TSS1 motion parsing, framing, statistics, dashboard history and CAP437 window (SPEC 4.4)."""
from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

DASHBOARD_HISTORY_SIZE = 60
CAP437_WINDOW_SIZE = 600
HEAVE_LIMIT = 20.0

# SPEC 4.4.2 regex as transcribed lacks the <sp> after HHHHHH (24 chars); layout + examples are 25.
_TSS1 = re.compile(r":[0-9A-Fa-f]{6} ([ \d-]{5})(\S)([ \d-]{5}) ([ \d-]{5})")
_NUMBER = re.compile(r" *-?\d+")


@dataclass(frozen=True)
class MotionRecord:
    heave: float
    pitch: float
    roll: float
    settled: bool
    received_at: datetime
    source_format: str = "TSS1"


def parse_tss1_line(line: str, received_at: datetime) -> Optional[MotionRecord]:
    """One framed 25-char TSS1 record -> MotionRecord, or None (caller counts the reject)."""
    match = _TSS1.fullmatch(line) if len(line) == 25 else None
    if match is None:
        return None
    heave, status, roll, pitch = match.groups()
    if not all(_NUMBER.fullmatch(f) for f in (heave, roll, pitch)):
        return None
    return MotionRecord(heave=round(int(heave) * 0.01, 2), pitch=round(int(pitch) * 0.01, 2),
                        roll=round(int(roll) * 0.01, 2), settled=status == "U",
                        received_at=received_at)


class LineFramer:
    """Splits a byte stream on CRLF only; never joins across a lost terminator."""

    def __init__(self) -> None:
        self._buffer = b""

    def feed(self, data: bytes) -> list[str]:
        *lines, self._buffer = (self._buffer + data).split(b"\r\n")
        return [line.decode("ascii", errors="replace") for line in lines]

    def flush(self) -> Optional[str]:
        """Return and drop the unterminated remainder (caller counts it as rejected), or None."""
        rest, self._buffer = self._buffer, b""
        return rest.decode("ascii", errors="replace") if rest else None


@dataclass(frozen=True)
class MotionMinuteSummary:
    record_time: datetime
    count: int
    heave_count: int
    heave_avg: Optional[float]
    heave_min: Optional[float]
    heave_max: Optional[float]
    pitch_avg: Optional[float]
    pitch_min: Optional[float]
    pitch_max: Optional[float]
    roll_avg: Optional[float]
    roll_min: Optional[float]
    roll_max: Optional[float]


class _Stat:
    def __init__(self) -> None:
        self.total, self.min, self.max, self.count = 0.0, None, None, 0

    def add(self, v: float) -> None:
        self.total += v
        self.count += 1
        self.min = v if self.min is None else min(self.min, v)
        self.max = v if self.max is None else max(self.max, v)

    def summary(self):
        avg = round(self.total / self.count, 4) if self.count else None
        return avg, self.min, self.max


class MotionStatisticsAccumulator:
    def __init__(self) -> None:
        self._reset()

    def _reset(self) -> None:
        self._heave, self._pitch, self._roll = _Stat(), _Stat(), _Stat()

    def add(self, record: MotionRecord) -> None:
        self._pitch.add(record.pitch)
        self._roll.add(record.roll)
        if abs(record.heave) <= HEAVE_LIMIT:
            self._heave.add(record.heave)

    def peek(self, time: datetime) -> MotionMinuteSummary:
        return MotionMinuteSummary(time, self._pitch.count, self._heave.count, *self._heave.summary(),
                                   *self._pitch.summary(), *self._roll.summary())

    def take(self, time: datetime) -> MotionMinuteSummary:
        summary = self.peek(time)
        self._reset()
        return summary


class MotionDashboardHistory:
    """Latest sample of each completed wall-clock second; the in-progress second is held back."""

    def __init__(self, size: int = DASHBOARD_HISTORY_SIZE) -> None:
        self._points: deque = deque(maxlen=size)
        self._pending: Optional[MotionRecord] = None

    def add(self, record: MotionRecord) -> None:
        if self._pending is not None and _second(self._pending) != _second(record):
            self._points.append(self._pending)
        self._pending = record

    def points(self) -> tuple:
        return tuple(self._points)


@dataclass(frozen=True)
class Cap437Snapshot:
    entries: int
    minutes: float
    text: str
    roll_min: Optional[float]
    roll_max: Optional[float]
    pitch_max: Optional[float]
    pitch_min: Optional[float]
    max_heave: Optional[float]
    cells: tuple = ()

    def last_exceed(self, pitch_lim, roll_lim, heave_lim) -> Optional[datetime]:
        return _last_exceed(self.cells, pitch_lim, roll_lim, heave_lim)


def _last_exceed(cells, pitch_lim, roll_lim, heave_lim) -> Optional[datetime]:
    """Second of the newest cell over a limit; a None limit ignores that axis."""
    for c in reversed(cells):
        if ((roll_lim is not None and (abs(c[0]) > roll_lim or abs(c[1]) > roll_lim))
                or (pitch_lim is not None and (abs(c[2]) > pitch_lim or abs(c[3]) > pitch_lim))
                or (heave_lim is not None and c[4] is not None and c[4] > heave_lim)):
            return c[5]
    return None


class Cap437Window:
    """Ring of per-second cells (roll_min, roll_max, pitch_max, pitch_min, max_heave(|h|<=20), second)."""

    def __init__(self, size: int = CAP437_WINDOW_SIZE) -> None:
        self._cells: deque = deque(maxlen=size)
        self._second = None
        self._cell: Optional[list] = None

    def add(self, record: MotionRecord) -> None:
        second = _second(record)
        if self._cell is not None and second != self._second:
            self._cells.append(tuple(self._cell))
            self._cell = None
        self._second = second
        h = abs(record.heave) if abs(record.heave) <= HEAVE_LIMIT else None
        if self._cell is None:
            self._cell = [record.roll, record.roll, record.pitch, record.pitch, h, second]
            return
        c = self._cell
        c[0], c[1] = min(c[0], record.roll), max(c[1], record.roll)
        c[2], c[3] = max(c[2], record.pitch), min(c[3], record.pitch)
        if h is not None:
            c[4] = h if c[4] is None else max(c[4], h)

    def last_exceed(self, pitch_lim, roll_lim, heave_lim) -> Optional[datetime]:
        return _last_exceed(self._cells, pitch_lim, roll_lim, heave_lim)

    def snapshot(self) -> Optional[Cap437Snapshot]:
        if not self._cells:
            return None
        entries = len(self._cells)
        minutes = entries / 60
        heaves = [c[4] for c in self._cells if c[4] is not None]
        return Cap437Snapshot(
            entries=entries, minutes=minutes, text=f"CAP 437 (Max over last {minutes:.1f} mins)",
            roll_min=min(c[0] for c in self._cells), roll_max=max(c[1] for c in self._cells),
            pitch_max=max(c[2] for c in self._cells), pitch_min=min(c[3] for c in self._cells),
            max_heave=max(heaves) if heaves else None, cells=tuple(self._cells))


def _second(record: MotionRecord) -> datetime:
    return record.received_at.replace(microsecond=0)


@dataclass(frozen=True)
class MotionSnapshot:
    status: str = "not_started"
    error: Optional[str] = None
    latest: Optional[MotionRecord] = None
    last_update_utc: Optional[datetime] = None
    valid_count: int = 0
    rejected_count: int = 0
    unsettled_count: int = 0
    dashboard_history: tuple = ()
    current_window: Optional[MotionMinuteSummary] = None
    last_minute_summary: Optional[MotionMinuteSummary] = None
    cap437: Optional[Cap437Snapshot] = None
