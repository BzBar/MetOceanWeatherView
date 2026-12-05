"""Current (ADCP) reader thread and frame sources (SPEC 2.2, 2.5, 3.1, 4.2)."""
from __future__ import annotations

import struct
from dataclasses import replace
from datetime import datetime, timezone
from typing import Optional

from config import SerialSettings
from current_adcp import AdcpError, FrameReadTimeout, NotVerifiedError, build_display
from input_reader import ThreadedReader
from serial_reader import open_serial

SERIAL_POLL_S = 0.25


class ListFrameSource:
    """FILE replay: pre-split frames; waits `delay` seconds before each frame; loops if `loop`."""

    def __init__(self, frames: list, delay: float, loop: bool = True) -> None:
        self._frames = list(frames)
        self._delay = delay
        self._loop = loop
        self._index = 0

    def open(self) -> None:
        pass

    def close(self) -> None:
        pass

    def read_frame(self, stop) -> Optional[bytes]:
        """Next frame, None if stopped during the wait; EOFError when replay is over."""
        if self._index >= len(self._frames):
            if not (self._loop and self._frames):
                raise EOFError
            self._index = 0
        if stop.wait(self._delay):
            return None
        frame = self._frames[self._index]
        self._index += 1
        return frame


class SerialFrameSource:
    """PORT: short serial polls fed to a frame assembler; raw chunks logged before parsing."""

    def __init__(self, serial_settings: SerialSettings, assembler, raw_log=None) -> None:
        self._settings = serial_settings
        self._assembler = assembler
        self._raw_log = raw_log
        self._port = None

    def open(self) -> None:
        self._port = open_serial(self._settings, timeout=SERIAL_POLL_S)
        self._assembler.reset()

    def close(self) -> None:
        if self._port is not None:
            self._port.close()
        if self._raw_log is not None:
            self._raw_log.close()

    def read_frame(self, stop) -> Optional[bytes]:
        data = self._port.read(self._port.in_waiting or 1)
        if data and self._raw_log is not None:
            self._raw_log.write_bytes(data)
        return self._assembler.feed(data)  # FrameReadTimeout after the idle limit


class CurrentSourceReader(ThreadedReader):
    thread_name = "metrtgen2-current-reader"

    def __init__(self, source, parser, setup, model, message_logger) -> None:
        super().__init__()
        self._source = source
        self._parser = parser
        self._setup = setup
        self.model = model
        self.message_logger = message_logger

    def _run(self) -> None:
        try:
            self._source.open()
            self.model.set_current_status("connected")
            self._loop()
        except EOFError:
            self.model.set_current_status("stopped")
        except Exception as exc:  # NotVerifiedError / unexpected: thread ends (SPEC 2.5)
            self.model.set_current_status("error", str(exc))
            self.message_logger.log_transport("error", f"current: {exc}")
        else:
            self.model.set_current_status("stopped")
        finally:
            self._source.close()

    def _loop(self) -> None:
        idle_logged = False
        while not self._stop.is_set():
            try:
                frame = self._source.read_frame(self._stop)
            except FrameReadTimeout as exc:
                self.model.set_current_status("connected", str(exc))
                if not idle_logged:  # one transport event per idle streak
                    self.message_logger.log_transport("timeout", f"current: {exc}")
                    idle_logged = True
                continue
            if frame is None:
                continue
            idle_logged = False
            try:
                record = self._parser(frame, self._setup)
                display = build_display(record, self._setup)
            except NotVerifiedError:
                raise
            except (AdcpError, ValueError, struct.error) as exc:  # per-frame, non-fatal
                self.model.set_current_status("connected", str(exc))
                continue
            received_at = datetime.now(timezone.utc)
            self.model.publish_current(replace(record, received_at=received_at), display, received_at)
