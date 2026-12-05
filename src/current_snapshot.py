"""Current (AWAC) dashboard snapshot containers (SPEC 6.A InputSnapshot fields)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from current_adcp import CurrentProfileRecord, DisplayModel

CURRENT_HISTORY_SIZE = 30


@dataclass(frozen=True)
class CurrentSample:
    record: CurrentProfileRecord
    display: DisplayModel
    received_at: datetime


@dataclass(frozen=True)
class CurrentSnapshot:
    status: str = "not_started"
    error: Optional[str] = None
    latest: Optional[CurrentSample] = None
    history: tuple = ()
    last_update_utc: Optional[datetime] = None

