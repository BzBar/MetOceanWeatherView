"""Motion reader thread: FILE chunks or PORT lines -> framer -> frame parser (SPEC 2.2, 3.1, 4.4)."""
from __future__ import annotations

from datetime import datetime, timezone

from config import SensorConfig
from input_reader import ThreadedReader
from motion import LineFramer, parse_tss1_line
from raw_log_file import RawLogFile
from serial_reader import open_serial

# DataFormat -> (framer_factory, frame_parser, PORT terminator); extension point (SPEC 4.6)
FORMATS = {"TSS1": (LineFramer, parse_tss1_line, b"\r\n")}
FILE_CHUNK_BYTES = 65_536


class MotionSourceReader(ThreadedReader):
    thread_name = "metrtgen2-motion-reader"

    def __init__(self, sensor: SensorConfig, model, message_logger) -> None:
        super().__init__()
        if sensor.data_format not in FORMATS:
            raise ValueError(f"[{sensor.section}] unsupported Motion DataFormat {sensor.data_format!r}")
        if sensor.file is None and sensor.serial is None:
            raise ValueError(f"[{sensor.section}] Motion reader needs a FILE or PORT source")
        self.sensor = sensor
        self.model = model
        self.message_logger = message_logger
        framer_factory, self._parse, self._terminator = FORMATS[sensor.data_format]
        self._framer = framer_factory()
        if sensor.serial is not None:
            self.join_timeout = sensor.serial.timeout_ms / 1000 + 1
        self._raw_log = RawLogFile(sensor.data_format, sensor.section) if sensor.log_raw else None

    def _handle_frame(self, frame: str) -> None:
        record = self._parse(frame, datetime.now(timezone.utc))
        if record is None:
            self.model.reject_motion()
        else:
            self.model.publish_motion(record)

    def _feed(self, data: bytes) -> list:
        if self._raw_log is not None:
            self._raw_log.write_bytes(data)  # all raw chunks, FILE and PORT (SPEC 3.3)
        return self._framer.feed(data)

    def _run(self) -> None:
        try:
            if self.sensor.file is not None:
                self._replay_file()
            else:
                self._read_port()
        except Exception as exc:
            self.model.set_motion_status("error", str(exc))
            self.message_logger.log_transport("error", f"motion: {exc}")
        else:
            self.model.set_motion_status("stopped")
        finally:
            if self._raw_log is not None:
                self._raw_log.close()

    def _replay_file(self) -> None:
        fs = self.sensor.file
        delay = fs.replay_interval_ms / 1000
        self.model.set_motion_status("connected")
        while not self._stop.is_set():
            waited = False
            with open(fs.path, "rb") as f:
                while chunk := f.read(FILE_CHUNK_BYTES):
                    for frame in self._feed(chunk):
                        self._handle_frame(frame)
                        waited = True
                        if self._stop.wait(delay):  # delay per frame
                            return
            if self._framer.flush() is not None:  # unterminated remainder at end of pass
                self.model.reject_motion()
            if not fs.loop:
                return
            if not waited and self._stop.wait(delay):  # no framed line (empty / no CRLF): no busy loop
                return

    def _read_port(self) -> None:
        s = self.sensor.serial
        port = open_serial(s)
        try:
            self.model.set_motion_status("connected")
            while not self._stop.is_set():
                data = port.read_until(self._terminator)
                if not data:  # empty read = timeout
                    self.model.set_motion_status("timeout", f"Timeout after {s.timeout_ms / 1000:g} seconds")
                    continue
                for frame in self._feed(data):
                    self._handle_frame(frame)
        finally:
            port.close()
