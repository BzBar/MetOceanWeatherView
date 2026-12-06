"""Server-side operational limit evaluation (PHASE3_DESIGN §4)."""
from __future__ import annotations

import math
from datetime import datetime
from typing import Optional

from config import OperationalLimits

# key -> (label, unit)
LIMIT_META = {"WindSpeedLimit": ("Wind", "kts"), "WindGustLimit": ("Gust", "kts"), "HsLimit": ("Hs", "m"),
              "HmaxLimit": ("Hmax", "m"), "PitchLimit": ("Pitch", "deg"), "RollLimit": ("Roll", "deg"),
              "HeaveLimit": ("Heave", "m"), "CurrentSpeedLimit": ("Current", "kts")}
_WORST_FIRST = ("red", "amber", "unknown", "green")


def _max(*values) -> Optional[float]:
    present = [v for v in values if v is not None]
    return max(present) if present else None


def _abs(value) -> Optional[float]:
    return None if value is None else abs(value)


def _value(key: str, snapshot, freshness: dict, now: datetime) -> Optional[float]:
    """Latest value for a limit key, or None when missing or its source is stale."""
    def fresh(source: str, updated) -> bool:
        return updated is not None and (now - updated).total_seconds() <= freshness[source]

    w = snapshot.weather
    if key in ("WindSpeedLimit", "WindGustLimit"):
        name = "wind_speed" if key == "WindSpeedLimit" else "wind_gust"
        if w is None or not fresh("met", snapshot.last_weather_update_utc):
            return None
        return _max(getattr(w, f"{name}_1"), getattr(w, f"{name}_2"))
    if key in ("HsLimit", "HmaxLimit"):
        wave = snapshot.wave_tide.latest_wave
        # wave_tide.last_update_utc also moves on tide records, so use the wave record's own time
        if wave is None or not fresh("wave_tide", wave.received_at):
            return None
        return wave.value("SigWaveHeight" if key == "HsLimit" else "MaxWaveHeight")
    if key == "CurrentSpeedLimit":
        sample = snapshot.current.latest
        if sample is None or not fresh("current", snapshot.current.last_update_utc):
            return None
        surface = sample.display.rose.get("surface")
        return None if surface is None else surface.speed
    latest = snapshot.motion.latest
    if latest is None or not fresh("motion", snapshot.motion.last_update_utc):
        return None
    return _abs(getattr(latest, {"PitchLimit": "pitch", "RollLimit": "roll", "HeaveLimit": "heave"}[key]))


def evaluate(snapshot, limits: OperationalLimits, freshness_seconds: dict, now: datetime) -> dict:
    items = []
    for key, limit in limits.limits.items():
        value = _value(key, snapshot, freshness_seconds, now)
        if value is None or not math.isfinite(value):
            value, status = None, "unknown"
            status = "unknown"
        elif value >= limit:
            status = "red"
        elif round(value, 9) >= round(limits.amber_fraction * limit, 9):  # 0.8*1.5 != 1.2 in floats
            status = "amber"
        else:
            status = "green"
        label, unit = LIMIT_META[key]
        items.append({"key": key, "label": label, "unit": unit, "value": value, "limit": limit, "status": status})
    statuses = {i["status"] for i in items}
    return {"overall": next((s for s in _WORST_FIRST if s in statuses), "green"), "items": items}
