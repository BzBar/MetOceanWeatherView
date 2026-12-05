"""Wave/Tide datagrams for LogWaveData / LogTideData, TBLWAVE / TBLTIDE (SPEC 8.3.3-8.3.4)."""
from __future__ import annotations

import math

from rtdatalogger_version import require_version

STAMP = "%Y-%m-%d %H:%M:%S"
WAVE_FIELDS = ("WaterLevel", "SigWaveHeight", "MaxWaveHeight", "ETAMin", "ETAMax", "MeanWavePeriod",
               "ZeroUpPeriod", "SpecPeakPeriod", "SigPeriod", "Energy", "PeakFrequency")
WAVE_DIRECTIONS = ("PeakDirection", "MeanDirection")
TIDE_FIELDS = ("Depth", "DepthSD", "Temperature", "TemperatureSD", "Conductivity", "ConductivitySD",
               "Turbidity", "TurbiditySD")


def _fmt(fmt, value, allow_negative=False) -> str:
    if value is None or math.isnan(value) or (value < 0 and not allow_negative):
        return "NULL"
    return fmt % (round(value) if fmt == "%d" else value)  # %d is round(), not truncation


def _head(record, kind, observed_at, sensor_depth, version) -> list:
    require_version(version)
    if record.kind != kind:
        raise ValueError(f"expected a {kind} record, got {record.kind!r}")
    return [observed_at.strftime(STAMP), _fmt("%.2f", sensor_depth)]


def format_wave_datagram(record, observed_at, sensor_depth, version) -> str:
    tokens = _head(record, "wave", observed_at, sensor_depth, version)
    tokens += [_fmt("%.6f", record.value(n)) for n in WAVE_FIELDS]
    tokens += [_fmt("%d", record.value(n)) for n in WAVE_DIRECTIONS]
    return ",".join(tokens)


def format_tide_datagram(record, observed_at, sensor_depth, version) -> str:
    tokens = _head(record, "tide", observed_at, sensor_depth, version)
    tokens += [_fmt("%.6f", record.value(n), allow_negative=(n == "Depth")) for n in TIDE_FIELDS]
    return ",".join(tokens)
