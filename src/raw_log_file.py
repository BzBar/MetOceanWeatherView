"""Raw data files RawData/<DataFormat>_<yymmddHHMMSS local>.txt with 5 MB rotation (SPEC 3.3)."""
from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path
from typing import Callable

from config import PROJECT_ROOT

MAX_FILE_BYTES = 5_000_000


class RawLogFile:
    def __init__(self, data_format: str, section: str = "", *, directory=PROJECT_ROOT / "RawData",
                 max_bytes: int = MAX_FILE_BYTES, now: Callable[[], datetime] = datetime.now) -> None:
        self._prefix = data_format or section
        self._directory = Path(directory)
        self._max_bytes = max_bytes
        self._now = now
        self._file = None
        self._lock = threading.Lock()
        self.path: Path | None = None

    def write(self, text: str) -> None:
        if not text.endswith(("\r\n", "\n")):
            text += "\r\n"
        with self._lock:
            f = self._ensure_file()
            f.write(text)
            f.flush()

    def write_bytes(self, data: bytes) -> None:
        with self._lock:
            f = self._ensure_file()
            f.buffer.write(data)
            f.buffer.flush()

    def close(self) -> None:
        with self._lock:
            if self._file is not None:
                self._file.close()
                self._file = None

    def _ensure_file(self):
        # Size checked before each write, so a file can exceed the limit by one write.
        if self._file is not None and self.path.stat().st_size >= self._max_bytes:
            self._file.close()
            self._file = None
        if self._file is None:
            self._directory.mkdir(parents=True, exist_ok=True)
            self.path = self._directory / f"{self._prefix}_{self._now():%y%m%d%H%M%S}.txt"
            self._file = self.path.open("a", encoding="utf-8", newline="")
        return self._file
