"""RM Young 12-token text record parser (SPEC 4.1.2)."""
from __future__ import annotations

import math
from datetime import datetime
from typing import Optional

from weather_snapshot import WeatherSnapshot

DATE_FORMATS = ("%y-%m-%d %H:%M:%S", "%d-%m-%y %H:%M:%S")  # first success wins (ambiguous dates)
TOKEN_COUNT = 12


def _number(token: str) -> Optional[float]:
    try:
        value = float(token)
    except ValueError:  # e.g. "******" = field unavailable
        return None
    return value if math.isfinite(value) else None


def _timestamp(text: str) -> Optional[datetime]:
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    return None


class RMYoungParser:
    def parse(self, raw: str, version: int) -> Optional[WeatherSnapshot]:
        tokens = raw.split()
        if len(tokens) != TOKEN_COUNT:
            return None
        observed_at = _timestamp(f"{tokens[0]} {tokens[1]}")
        if observed_at is None:
            return None
        v = [_number(t) for t in tokens[2:]]
        return WeatherSnapshot(observed_at=observed_at, version=version,
                               wind_speed_1=v[0], wind_direction_1=v[1], wind_gust_1=v[2],
                               wind_speed_2=v[3], wind_direction_2=v[4], wind_gust_2=v[5],
                               temperature=v[6], humidity=v[7], pressure=v[8], rainfall=v[9],
                               raw_message=raw)
