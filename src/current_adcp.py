"""AWAC / Continental ADCP current profile parsing (SPEC 4.2)."""
from __future__ import annotations

import logging
import math
import re
import struct
import time
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Callable, Optional


class AdcpError(ValueError):
    pass


class AdcpConfigError(AdcpError):
    pass


@dataclass(frozen=True)
class AdcpSetup:
    head_depth: float
    blanking: float
    bin_size: float
    number_of_bins: int
    interval: int
    q: int
    depth_offset: float
    max_grid_bin: int
    mid_grid_bin: int
    data_grid_rows: int
    data_grid_interval: int


def derive_setup(head_depth: float, blanking: float, bin_size: float, number_of_bins: int) -> AdcpSetup:
    """LabVIEW sub_Read_ADCP_Config (grid divisor 26)."""
    if number_of_bins < 1 or bin_size <= 0:
        raise AdcpConfigError(f"invalid ADCP geometry: NumberOfBins={number_of_bins}, BinSize={bin_size}")
    interval = (number_of_bins - 1) // 26 + 1
    q = (number_of_bins - 1) // interval
    return AdcpSetup(head_depth, blanking, bin_size, number_of_bins, interval, q,
                     depth_offset=head_depth + blanking, max_grid_bin=interval * q + 1,
                     mid_grid_bin=interval * (q // 2) + 1, data_grid_rows=q + 1,
                     data_grid_interval=interval)


LOG = logging.getLogger(__name__)
KNOTS_PER_MM_S = 0.0019438444
SYNC = 0xA5
AWAC_RECORD_ID = 0x20
CELLS_START = 2 + 28 + 88
MAX_FRAME_BYTES = 510  # Units is one byte counted in 2-byte words
CHECKSUM_SEED = 0xB58C
IDLE_TIMEOUT_S = 5.0
LEVELS = ("deepest", "middle", "surface")  # history_values order
_CONT_HEADER = re.compile(r"^\s*\S+\s+(\d{4}|\d{2})\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(-?\d+)")


class DataFormat(Enum):
    AWAC = "AWAC"
    CONTINENTAL = "CONTINENTAL"
    WORKHORSE = "WORKHORSE"
    WORKHORSE_PD8 = "WORKHORSE_PD8"


class ChecksumError(AdcpError):
    code = 5050

    def __init__(self, message: str = "Checksum Error"):
        super().__init__(message)


class NotVerifiedError(AdcpError):
    pass


class FrameReadTimeout(AdcpError):
    pass


@dataclass(frozen=True)
class AwacLayout:
    number_of_bins: int
    frame_length: int
    cells_start: int = CELLS_START


def awac_layout(number_of_bins: int) -> AwacLayout:
    length = CELLS_START + 9 * number_of_bins + 2
    length += length % 2
    if length > MAX_FRAME_BYTES:
        raise AdcpConfigError(f"AWAC frame for {number_of_bins} bins is {length} bytes (> {MAX_FRAME_BYTES})")
    return AwacLayout(number_of_bins, length)


@dataclass(frozen=True)
class CurrentBin:
    depth: float
    speed_kts: float
    dir_deg: float
    type: int = 0  # 0 = ADCP
    temperature: Optional[float] = None


@dataclass(frozen=True)
class CurrentProfileRecord:
    data_format: DataFormat
    record_time: Optional[datetime]
    temperature: Optional[float]
    bins: tuple
    received_at: Optional[datetime] = None


@dataclass(frozen=True)
class RoseValue:
    depth: float
    speed: float
    direction: float


@dataclass(frozen=True)
class DisplayModel:
    profile_speed: list  # [(depth, speed_kts)]
    profile_dir: list  # [(depth, dir_deg)]
    rose: dict  # level -> RoseValue | None
    rose_depth: dict  # level -> depth | None
    grid: list  # [("11m", "0.4kts", "126°")]


def _require_supported(fmt: DataFormat) -> None:
    if fmt not in (DataFormat.AWAC, DataFormat.CONTINENTAL):
        raise NotVerifiedError(f"Current DataFormat {fmt.value} is not verified")


def awac_checksum(frame: bytes) -> int:
    """(0xB58C + sum of u16LE words of frame[:-2]) mod 65536."""
    body = frame[:-2]
    return (CHECKSUM_SEED + sum(struct.unpack(f"<{len(body) // 2}H", body))) & 0xFFFF


def _checksum_ok(frame: bytes) -> bool:
    return (len(frame) >= 4 and len(frame) % 2 == 0 and frame[0] == SYNC
            and awac_checksum(frame) == struct.unpack_from("<H", frame, len(frame) - 2)[0])


def _bcd(b: int) -> int:
    b = min(b, 99)  # LabVIEW clamps the input byte
    return 10 * (b >> 4) + (b & 15)


def _make_bin(i: int, speed_mm_s: int, dir10: int, setup: AdcpSetup, temperature) -> CurrentBin:
    return CurrentBin(depth=(i + 1) * setup.bin_size + setup.head_depth + setup.blanking,
                      speed_kts=speed_mm_s * KNOTS_PER_MM_S, dir_deg=dir10 * 0.1,
                      temperature=temperature if i == 0 else None)  # only bin 1 carries temperature


def parse_awac(frame: bytes, setup: AdcpSetup, layout: AwacLayout) -> CurrentProfileRecord:
    n = layout.number_of_bins
    if len(frame) % 2:
        raise AdcpError(f"odd AWAC frame length {len(frame)}")
    if len(frame) < 4 or frame[0] != SYNC or frame[1] != AWAC_RECORD_ID:
        raise AdcpError("not an AWAC 0x20 record")
    if len(frame) != layout.frame_length or frame[2] * 2 != len(frame) or n != setup.number_of_bins:
        raise AdcpError(f"AWAC frame length {len(frame)} does not match {n} bins ({layout.frame_length})")
    if not _checksum_ok(frame):
        raise ChecksumError()
    minute, second, day, hour, year, month = (_bcd(b) for b in frame[4:10])
    try:
        record_time = datetime(2000 + year, month, day, hour, minute, second)
    except ValueError:
        LOG.warning("invalid AWAC date %s", frame[4:10].hex(" "))
        record_time = None
    temperature = struct.unpack_from("<h", frame, 28)[0] * 0.01
    beam1 = struct.unpack_from(f"<{n}h", frame, layout.cells_start)
    beam2 = struct.unpack_from(f"<{n}h", frame, layout.cells_start + 2 * n)
    bins = []
    for i, (a, b) in enumerate(zip(beam1, beam2)):
        bearing = (450 - 180 * math.atan2(b, a) / math.pi) % 360
        bins.append(_make_bin(i, round(math.hypot(a, b)), round(10 * bearing), setup, temperature))
    return CurrentProfileRecord(DataFormat.AWAC, record_time, temperature, tuple(bins))


def _lines(frame) -> list:
    text = frame.decode("ascii", "replace") if isinstance(frame, (bytes, bytearray)) else frame
    return [line.rstrip("\n") for line in text.splitlines(keepends=True)]


def parse_continental(frame, setup: AdcpSetup) -> CurrentProfileRecord:
    record_time = temperature = None
    cells = []
    for line in _lines(frame):
        if len(line) in (47, 48):
            m = _CONT_HEADER.match(line)
            if m:
                year, month, day, hour, minute, second, temp = (int(g) for g in m.groups())
                try:
                    record_time = datetime(year + 2000 if year < 100 else year, month, day, hour, minute, second)
                except ValueError:
                    LOG.warning("invalid Continental date %r", line)
                temperature = temp * 0.01
        elif len(line) in (15, 16):  # %3d%7d%5d = bin, speed mm/s, dir*10
            try:
                cells.append((int(line[0:3]), int(line[3:10]), int(line[10:15])))
            except ValueError:
                LOG.warning("bad Continental cell line %r", line)
    bins = tuple(_make_bin(number - 1, speed, dir10, setup, temperature) for number, speed, dir10 in cells)
    return CurrentProfileRecord(DataFormat.CONTINENTAL, record_time, temperature, bins)


class _Assembler:
    def __init__(self, clock: Callable[[], float] = time.monotonic, timeout: float = IDLE_TIMEOUT_S):
        self._clock = clock
        self._timeout = timeout
        self.reset()

    def reset(self) -> None:
        self._buffer = bytearray()
        self._last_data = self._clock()
        self._warned = False

    def feed(self, data: bytes) -> Optional[bytes]:
        now = self._clock()
        if not data:
            if now - self._last_data > self._timeout:
                self.reset()  # partial frame dropped
                raise FrameReadTimeout(f"no Current data for {self._timeout:.1f} s")
            return None
        self._last_data = now
        return self._add(data)


class AwacFrameAssembler(_Assembler):
    """LabVIEW sub_Current_ReadPort framing: completes only when len == Units*2 exactly."""

    def _add(self, data: bytes) -> Optional[bytes]:
        self._buffer += data
        if not self._buffer or self._buffer[0] != SYNC:
            start = self._buffer.find(SYNC)
            del self._buffer[:start if start >= 0 else len(self._buffer)]
        if len(self._buffer) <= 2:
            return None
        frame_type, units = self._buffer[1], self._buffer[2]
        if frame_type > 0 and units > 0 and len(self._buffer) == units * 2:
            frame = bytes(self._buffer)
            self.reset()
            return frame
        if frame_type > 0 and units > 0 and len(self._buffer) > units * 2 and not self._warned:
            self._warned = True
            LOG.warning("AWAC buffer %d bytes exceeds frame length %d; frame never completes",
                        len(self._buffer), units * 2)
        return None


class ContinentalFrameAssembler(_Assembler):
    def __init__(self, number_of_bins: int, clock: Callable[[], float] = time.monotonic,
                 timeout: float = IDLE_TIMEOUT_S):
        self._lines_per_frame = number_of_bins + 1
        super().__init__(clock, timeout)

    def _add(self, data: bytes) -> Optional[bytes]:
        self._buffer += data
        if self._buffer.count(b"\n") == self._lines_per_frame:
            frame = bytes(self._buffer)
            self.reset()
            return frame
        return None


def make_parser(fmt: DataFormat) -> Callable[[bytes, AdcpSetup], CurrentProfileRecord]:
    _require_supported(fmt)
    if fmt is DataFormat.AWAC:
        return lambda frame, setup: parse_awac(frame, setup, awac_layout(setup.number_of_bins))
    return parse_continental


def make_assembler(fmt: DataFormat, setup: AdcpSetup, clock: Callable[[], float] = time.monotonic):
    _require_supported(fmt)
    if fmt is DataFormat.AWAC:
        awac_layout(setup.number_of_bins)  # AdcpConfigError if the frame cannot fit
        return AwacFrameAssembler(clock)
    return ContinentalFrameAssembler(setup.number_of_bins, clock)


def extract_frames(fmt: DataFormat, data: bytes, setup: AdcpSetup) -> list:
    """FILE replay: split a capture into frames; AWAC keeps only checksum-valid frames."""
    _require_supported(fmt)
    if fmt is DataFormat.CONTINENTAL:
        lines = data.splitlines(keepends=True)
        step = setup.number_of_bins + 1
        return [b"".join(lines[i:i + step]) for i in range(0, len(lines) - step + 1, step)]
    awac_layout(setup.number_of_bins)
    frames, pos = [], 0
    while (pos := data.find(SYNC, pos)) >= 0:
        length = data[pos + 2] * 2 if pos + 2 < len(data) else 0
        candidate = data[pos:pos + length]
        if (pos + 1 < len(data) and data[pos + 1] > 0 and length > 0 and len(candidate) == length
                and _checksum_ok(candidate)):
            frames.append(candidate)
            pos += length
        else:
            pos += 1
    return frames


def build_display(record: CurrentProfileRecord, setup: AdcpSetup) -> DisplayModel:
    bins = record.bins
    rows = {"deepest": setup.max_grid_bin - 1, "middle": setup.mid_grid_bin - 1, "surface": 0}
    rose = {level: (RoseValue(bins[i].depth, bins[i].speed_kts, bins[i].dir_deg) if i < len(bins) else None)
            for level, i in rows.items()}
    grid = [(f"{round(b.depth)}m", f"{b.speed_kts:.1f}kts", f"{round(b.dir_deg):03d}°")
            for b in bins[:setup.data_grid_rows * setup.data_grid_interval:setup.data_grid_interval]]
    return DisplayModel(profile_speed=[(b.depth, b.speed_kts) for b in bins],
                        profile_dir=[(b.depth, b.dir_deg) for b in bins], rose=rose,
                        rose_depth={level: v.depth if v else None for level, v in rose.items()}, grid=grid)


def history_values(display) -> Optional[tuple]:
    """(deepest spd, dir, middle spd, dir, surface spd, dir) or None unless all 3 rose depths exist."""
    rose = display.rose
    if any(rose.get(level) is None for level in LEVELS):
        return None
    return tuple(v for level in LEVELS for v in (rose[level].speed, rose[level].direction))
