"""Current (AWAC) dashboard snapshot containers (SPEC 6.A InputSnapshot fields)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

CURRENT_HISTORY_SIZE = 30
ROSE_LEVELS = ("deepest", "middle", "surface")


@dataclass(frozen=True)
class CurrentSample:
    record: Any  # CurrentProfileRecord (T05)
    display: Any  # DisplayModel (T05)
    received_at: datetime


@dataclass(frozen=True)
class CurrentSnapshot:
    status: str = "not_started"
    error: Optional[str] = None
    latest: Optional[CurrentSample] = None
    history: tuple = ()
    last_update_utc: Optional[datetime] = None


def rose_history_values(display) -> Optional[tuple]:
    """(deepest spd, dir, middle spd, dir, surface spd, dir) or None unless all 3 rose depths exist.

    T05: replace with current_adcp.history_values(display) (same order).
    """
    rose = display.rose
    if any(rose.get(level) is None for level in ROSE_LEVELS):
        return None
    return tuple(v for level in ROSE_LEVELS for v in (rose[level].speed, rose[level].direction))
