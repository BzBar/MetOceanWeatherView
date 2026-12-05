"""Weather PORT reader: serial read_until(terminator), terminator kept in the text (SPEC 3.1)."""
from __future__ import annotations

from typing import Optional

import serial

from config import SerialSettings
from input_reader import RawMessageReader


def open_serial(s: SerialSettings, timeout: Optional[float] = None):
    """Open the configured port (called inside the reader thread; failure ends the thread)."""
    return serial.serial_for_url(
        s.port, baudrate=s.baud_rate, bytesize=s.data_bits, parity=s.parity, stopbits=s.stop_bits,
        timeout=s.timeout_ms / 1000 if timeout is None else timeout,
        rtscts=s.flow_control == "rtscts", xonxoff=s.flow_control == "xonxoff")


class SerialReader(RawMessageReader):
    def __init__(self, serial_settings: SerialSettings, model, message_logger, publish) -> None:
        super().__init__(model, message_logger, publish)
        self.serial_settings = serial_settings
        self.join_timeout = serial_settings.timeout_ms / 1000 + 1

    def _read_loop(self) -> None:
        s = self.serial_settings
        terminator = s.line_terminator.encode(s.encoding)
        port = open_serial(s)
        try:
            self._set_connected()
            while not self._stop.is_set():
                chunk = port.read_until(terminator)
                if chunk:  # empty = serial timeout, ignored (SPEC 2.5)
                    self.emit_raw_message(chunk.decode(s.encoding, errors="replace"))
        finally:
            port.close()


def main(config_path=None) -> None:
    """Standalone print loop: raw weather messages every DashboardRefreshSeconds (SPEC 5.5)."""
    import os
    import time

    from config import PROJECT_ROOT, load_settings
    from message_logger import MessageLogger
    from shared_model import SharedInputModel

    settings = load_settings(config_path or os.environ.get("METRTGEN2_CONFIG",
                                                           PROJECT_ROOT / "config" / "metrtgen2.ini"))
    if settings.serial is None:
        raise SystemExit("serial_reader requires the active sensor in Port mode.")
    model = SharedInputModel()
    reader = SerialReader(settings.serial, model, MessageLogger(settings.application.capture_directory),
                          lambda raw: None)
    reader.start()
    try:
        while True:
            time.sleep(settings.dashboard.refresh_seconds)
            snap = model.snapshot()
            print(f"{snap.connection_status} {snap.last_update_utc} {snap.latest_raw_message!r}", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        reader.stop()


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else None)
