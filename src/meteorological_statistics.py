"""Accumulates calibrated weather records into a one-minute summary (SPEC 4.1.4)."""
from __future__ import annotations

import math
from datetime import datetime
from typing import Optional

from meteorological_summary import MeteorologicalSummary
from weather_snapshot import WeatherSnapshot


def _max(prev: Optional[float], value: Optional[float]) -> Optional[float]:
    return prev if value is None else value if prev is None else max(prev, value)


def _mean_direction(sin_total: float, cos_total: float, count: int) -> Optional[float]:
    return math.degrees(math.atan2(sin_total, cos_total)) % 360 if count else None


def _average(total: float, count: int) -> Optional[float]:
    return total / count if count else None


class MeteorologicalStatisticsAccumulator:
    def __init__(self) -> None:
        self._reset()

    def _reset(self) -> None:
        self.no_of_wind = self.no_of_misc = 0
        self.ws1_total = self.ws2_total = 0.0
        self.wd1_sin_total = self.wd1_cos_total = self.wd2_sin_total = self.wd2_cos_total = 0.0
        self.wg1_max = self.wg2_max = None
        self.temperature_total = self.pressure_total = self.humidity_total = self.rainfall = 0.0

    def accumulate(self, calibrated: WeatherSnapshot, have_wind: bool, have_misc: bool) -> None:
        w = calibrated
        if have_wind:
            self.no_of_wind += 1
            self.ws1_total += w.wind_speed_1 or 0
            self.ws2_total += w.wind_speed_2 or 0
            wd1, wd2 = math.radians(w.wind_direction_1 or 0), math.radians(w.wind_direction_2 or 0)
            self.wd1_sin_total += math.sin(wd1)
            self.wd1_cos_total += math.cos(wd1)
            self.wd2_sin_total += math.sin(wd2)
            self.wd2_cos_total += math.cos(wd2)
            self.wg1_max = _max(self.wg1_max, w.wind_gust_1)
            self.wg2_max = _max(self.wg2_max, w.wind_gust_2)
        if have_misc:
            self.no_of_misc += 1
            self.temperature_total += w.temperature or 0
            self.pressure_total += w.pressure or 0
            self.humidity_total += w.humidity or 0
            self.rainfall += w.rainfall or 0

    def take(self, observed_at: datetime) -> MeteorologicalSummary:
        summary = MeteorologicalSummary(
            record_time=observed_at, no_of_wind=self.no_of_wind, no_of_misc=self.no_of_misc,
            ws1_average=_average(self.ws1_total, self.no_of_wind),
            wd1_mean=_mean_direction(self.wd1_sin_total, self.wd1_cos_total, self.no_of_wind),
            wg1_max=self.wg1_max,
            ws2_average=_average(self.ws2_total, self.no_of_wind),
            wd2_mean=_mean_direction(self.wd2_sin_total, self.wd2_cos_total, self.no_of_wind),
            wg2_max=self.wg2_max,
            temperature_average=_average(self.temperature_total, self.no_of_misc),
            pressure_average=_average(self.pressure_total, self.no_of_misc),
            humidity_average=_average(self.humidity_total, self.no_of_misc),
            rainfall=self.rainfall,
        )
        self._reset()
        return summary
