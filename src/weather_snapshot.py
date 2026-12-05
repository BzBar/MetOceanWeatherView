"""Typed weather record published by the RM Young pipeline (SPEC 2.4)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class WeatherSnapshot:
    observed_at: datetime  # naive, parsed from the record (sensor clock)
    version: int
    wind_speed_1: Optional[float]
    wind_direction_1: Optional[float]
    wind_gust_1: Optional[float]
    wind_speed_2: Optional[float]
    wind_direction_2: Optional[float]
    wind_gust_2: Optional[float]
    temperature: Optional[float]
    humidity: Optional[float]
    pressure: Optional[float]
    rainfall: Optional[float]
    raw_message: str
