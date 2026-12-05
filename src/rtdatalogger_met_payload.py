"""Meteorology datagram for LogMetData / TBLMETDATA (SPEC 8.3.1)."""
from __future__ import annotations

import math

from rtdatalogger_version import require_version

STAMP = "%Y-%m-%d %H:%M:%S"


def _value(enabled, value) -> str:
    if not enabled or value is None or not math.isfinite(value):
        return "NULL"
    return "%.1f" % value


def format_met_datagram(summary, calibration, version, pressure_available) -> str:
    require_version(version)
    c, s = calibration, summary
    ws1, ws2 = c.wind_speed_1.enabled, c.wind_speed_2.enabled
    values = (
        (c.temperature.enabled, s.temperature_average),
        (c.pressure.enabled and pressure_available, s.pressure_average),
        (c.humidity.enabled, s.humidity_average),
        (c.rainfall.enabled, s.rainfall),
        (ws1, s.ws1_average), (c.wind_direction_1.enabled, s.wd1_mean), (ws1, s.wg1_max),  # gust1 <- WindSpeed1
        (ws2, s.ws2_average), (c.wind_direction_2.enabled, s.wd2_mean), (ws2, s.wg2_max),
    )
    return ",".join([s.record_time.strftime(STAMP)] + [_value(e, v) for e, v in values])
