"""Demo-only deterministic synthetic history so every 24 h trend is full (T33). Never used with the shipped INI."""
from __future__ import annotations

import logging
import math
import random
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from wave_tide import WaveTideField, WaveTideRecord
from weather_snapshot import WeatherSnapshot

WEATHER_STEP_S = 60
WAVE_STEP_S = 600
TIDE_PERIOD_H = 12.42
CURRENT_ROWS = 30
log = logging.getLogger(__name__)


def _smooth(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _weather(first, hours: int):
    """Snapshots for the `hours` before `first.observed_at`, ending at the sample before it."""
    rng = random.Random(33)
    n = hours * 3600 // WEATHER_STEP_S
    base_p = first.pressure if first.pressure is not None else 1010.0
    base_rain = first.rainfall if first.rainfall is not None else 0.0

    def shape_p(h):  # diurnal (flat at the end) + a 2.3 hPa fall over the final 3 h
        return math.cos(2 * math.pi * (h - hours) / 24) + 2.3 * min(1.0, max(0.0, (hours - h) / 3))

    shape_end = shape_p(hours)
    out = []
    for i in range(n):
        h = hours - (n - i) * WEATHER_STEP_S / 3600  # hours since seed start
        peak = math.exp(-((h - 0.62 * hours) / (0.16 * hours)) ** 2)  # one windy spell
        s1 = 11 + 21 * peak + rng.gauss(0, 0.8)
        s2 = 0.94 * s1 + rng.gauss(0, 0.6)
        day = math.sin(2 * math.pi * (h - 9) / 24)
        rain = base_rain + 4.0 * _smooth((h - 0.25 * hours) / 1.0) + 7.0 * _smooth((h - 0.67 * hours) / 1.5)
        out.append(replace(
            first, observed_at=first.observed_at - timedelta(seconds=(n - i) * WEATHER_STEP_S),
            wind_speed_1=max(0.0, s1), wind_speed_2=max(0.0, s2),
            wind_gust_1=max(0.0, s1) * 1.3 + abs(rng.gauss(0, 0.8)), wind_gust_2=max(0.0, s2) * 1.3 + abs(rng.gauss(0, 0.8)),
            wind_direction_1=(200 + 45 * h / hours + rng.gauss(0, 2)) % 360,
            wind_direction_2=(208 + 45 * h / hours + rng.gauss(0, 2)) % 360,
            pressure=base_p + shape_p(h) - shape_end + rng.gauss(0, 0.05),
            temperature=29 + 2 * day + rng.gauss(0, 0.1), humidity=72 - 12 * day + rng.gauss(0, 0.5),
            rainfall=rain, raw_message=""))
    return out


def _fields(**values):
    return tuple(WaveTideField(k, v, None) for k, v in values.items())


def seed(model, hours: int, tide_sensor_depth: float, now: datetime = None) -> None:
    """Fill history on `model` as if it had run for `hours` already (wave/tide/current now, weather lazily)."""
    now = now or datetime.now(timezone.utc)
    rng = random.Random(34)
    model.seed_weather(WeatherSnapshot(  # baro source for tide records that arrive before the first real sample
        now.replace(tzinfo=None), 0, None, None, None, None, None, None, None, None, 1010.0, None, ""))
    model.weather_backfill = lambda first: _weather(first, hours)

    n = hours * 3600 // WAVE_STEP_S
    for i in range(n):
        h = -(n - 1 - i) * WAVE_STEP_S / 3600  # hours relative to now
        at = now + timedelta(hours=h)
        swell = -math.cos(2 * math.pi * h / 16)  # calm now (matches the replay), swell peak 8 h ago
        hs = 0.9 + 0.4 * swell + rng.gauss(0, 0.03)
        tp = 5.5 + 1.2 * swell + rng.gauss(0, 0.1)
        level = 1.8 + 1.2 * math.sin(2 * math.pi * h / TIDE_PERIOD_H + 0.5)
        peak_dir = 250 + 15 * math.sin(2 * math.pi * h / 20)
        model.publish_wave_tide(WaveTideRecord("wave", "MidasDWR", at, _fields(
            WaterLevel=level, SigWaveHeight=hs, MaxWaveHeight=hs * (1.7 + rng.gauss(0, 0.05)),
            MeanWavePeriod=0.8 * tp, ZeroUpPeriod=0.75 * tp, SpecPeakPeriod=tp,
            PeakDirection=peak_dir, MeanDirection=peak_dir - 8)))
        model.publish_wave_tide(WaveTideRecord("tide", "MidasDWR", at, _fields(
            Depth=tide_sensor_depth + level, Temperature=28 + 0.4 * math.sin(2 * math.pi * h / 24),
            Conductivity=52 + 0.6 * math.sin(2 * math.pi * h / TIDE_PERIOD_H))))

    model.seed_current_history([(
        (t := (now - timedelta(seconds=WAVE_STEP_S * (CURRENT_ROWS - 1 - i)))).timestamp(),
        *_current(t.timestamp() / 3600, rng)) for i in range(CURRENT_ROWS)])
    log.warning("DEMO: seeded %d h synthetic history", hours)


def _current(hours: float, rng) -> tuple:
    """deepest, middle, surface (speed kts, direction deg to); tidal cycle, surface fastest."""
    ebb = math.sin(2 * math.pi * hours / TIDE_PERIOD_H)
    out = []
    for peak, base_dir in ((0.35, 150), (0.55, 140), (0.75, 130)):
        out += [max(0.1, min(0.8, 0.45 * peak / 0.55 + 0.35 * peak / 0.75 * ebb + rng.gauss(0, 0.01))),
                (base_dir + 25 * ebb) % 360]
    return tuple(out)
