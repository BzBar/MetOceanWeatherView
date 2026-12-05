"""Weather FILE replay: one message per line, FileReadDelay after every line (SPEC 3.1)."""
from __future__ import annotations

from config import FileSettings
from input_reader import RawMessageReader


class FileReader(RawMessageReader):
    def __init__(self, file_settings: FileSettings, model, message_logger, publish) -> None:
        super().__init__(model, message_logger, publish)
        self.file_settings = file_settings

    def _read_loop(self) -> None:
        fs = self.file_settings
        self._set_connected()
        while not self._stop.is_set():
            waited = False
            with open(fs.path, encoding="utf-8-sig") as f:  # missing/removed file -> error, no retry
                for line in f:
                    waited = True
                    line = line.rstrip("\r\n")
                    if line:
                        self.emit_raw_message(line)
                    # SPEC 2.3 sleep is not interruptible; Event.wait keeps the pacing and lets stop() return fast.
                    if self._stop.wait(fs.replay_interval_ms / 1000):
                        return
            if not fs.loop:
                return
            if not waited and self._stop.wait(fs.replay_interval_ms / 1000):  # empty file: no busy loop
                return
