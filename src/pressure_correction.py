"""Barometric pressure height correction (SPEC 4.1.3 step 4)."""
from __future__ import annotations

from typing import Optional


def correct_pressure(calibrated: Optional[float], enabled: bool, pressure_height: float) -> Optional[float]:
    if not enabled or calibrated is None:
        return calibrated
    if calibrated <= 0:
        return None
    alt = 44330.77 - 11880.32 * calibrated ** 0.190263
    base = 1 - 0.00665 * (alt - pressure_height) / 288.15
    if base <= 0:
        return None
    return 1013.25 * base ** 5.25588
