"""NDJSON capture of raw messages and transport events (SPEC 3.3)."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


class MessageLogger:
    def __init__(self, capture_directory) -> None:
        self.capture_directory = Path(capture_directory)
        self.capture_directory.mkdir(parents=True, exist_ok=True)
        self.path = self.capture_directory / "raw-messages.ndjson"
        self._lock = threading.Lock()

    def log_raw_message(self, raw_message: str, received_at: datetime) -> None:
        self._append({"event_type": "raw_message", "received_at_utc": _utc_iso(received_at),
                      "raw_message": raw_message})

    def log_transport(self, state: str, detail: Optional[str] = None,
                      occurred_at: Optional[datetime] = None) -> None:
        event = {"event_type": "transport",
                 "occurred_at_utc": _utc_iso(occurred_at or datetime.now(timezone.utc)), "state": state}
        if detail is not None:
            event["detail"] = detail
        self._append(event)

    def _append(self, event: dict) -> None:
        line = json.dumps(event, separators=(",", ":"), ensure_ascii=True) + "\n"
        with self._lock, self.path.open("a", encoding="utf-8", newline="\n") as f:
            f.write(line)


def _utc_iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()
