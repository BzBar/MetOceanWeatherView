"""One-minute Meteorology summary consumed by the Met payload formatter (SPEC 4.1.4, 8.3.1)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class MeteorologicalSummary:
    record_time: datetime
    no_of_wind: int
    no_of_misc: int
    ws1_average: Optional[float]
    wd1_mean: Optional[float]
    wg1_max: Optional[float]
    ws2_average: Optional[float]
    wd2_mean: Optional[float]
    wg2_max: Optional[float]
    temperature_average: Optional[float]
    pressure_average: Optional[float]
    humidity_average: Optional[float]
    rainfall: float  # sum over the window, not an average
    pressure_available: bool = False  # a raw pressure was seen in the window
