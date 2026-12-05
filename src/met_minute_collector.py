"""Collects weather records between RTDataLogger Met ticks (SPEC 4.1.4)."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime

from meteorological_statistics import MeteorologicalStatisticsAccumulator
from meteorological_summary import MeteorologicalSummary
from weather_snapshot import WeatherSnapshot


class MetMinuteCollector:
    def __init__(self) -> None:
        self._accumulator = MeteorologicalStatisticsAccumulator()
        self.sample_count = 0
        self._pressure_seen = False

    def observe(self, raw: WeatherSnapshot, calibrated: WeatherSnapshot) -> None:
        # Flags come from the raw record: calibration turns disabled/missing values into 0.0.
        have_wind = raw.wind_speed_1 is not None or raw.wind_speed_2 is not None
        have_misc = any(v is not None for v in (raw.temperature, raw.humidity, raw.pressure))
        self._accumulator.accumulate(calibrated, have_wind, have_misc)
        self._pressure_seen = self._pressure_seen or raw.pressure is not None
        self.sample_count += 1

    def take(self, observed_at: datetime) -> MeteorologicalSummary:
        summary = replace(self._accumulator.take(observed_at), pressure_available=self._pressure_seen)
        self.sample_count, self._pressure_seen = 0, False
        return summary
