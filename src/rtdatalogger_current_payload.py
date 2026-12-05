"""Current profile datagram for LogCurrentData / TBLCURRENT (SPEC 8.3.2)."""
from __future__ import annotations

import math

from rtdatalogger_version import require_version

STAMP = "%Y-%m-%d %H:%M:%S"
SENSOR_TYPE_OFFSET = 31  # ADCP 0->31, 730D 1->32, DWR 2->33


def _field(fmt, value) -> str:
    if value is None or math.isnan(value) or value < 0:
        return ",NULL"
    return "," + fmt % (round(value) if fmt == "%d" else value)  # %d is round(), not truncation


def format_current_datagram(record, observed_at, version) -> str:
    require_version(version)
    if not record.bins:
        raise ValueError("empty current profile")
    stamp = observed_at.strftime(STAMP)
    return "".join(
        stamp + _field("%.2f", b.depth) + _field("%d", b.type + SENSOR_TYPE_OFFSET)
        + _field("%.2f", b.temperature) + _field("%.2f", b.speed_kts) + _field("%d", b.dir_deg) + ";"
        for b in record.bins)
