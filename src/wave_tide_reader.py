"""Wave/Tide reader thread: FILE replay or PORT lines -> MidasDWR/730D parser (SPEC 2.2, 3.1, 4.3)."""
from __future__ import annotations

from datetime import datetime, timezone

from config import SensorConfig
from input_reader import ThreadedReader
from raw_log_file import RawLogFile
from serial_reader import open_serial
from wave_tide import MidasDWRParser, Parse730DParser

PARSERS = {"MidasDWR": MidasDWRParser, "730D": Parse730DParser}
BARO_MAX_AGE_S = 7200


class WaveTideSourceReader(ThreadedReader):
    def __init__(self, sensor: SensorConfig, model, message_logger, water_level_correction: float = 0.0) -> None:
        super().__init__()
        if sensor.data_format not in PARSERS:
            raise ValueError(f"[{sensor.section}] unsupported Wave/Tide DataFormat {sensor.data_format!r}")
        if sensor.file is None and sensor.serial is None:
            raise ValueError(f"[{sensor.section}] Wave/Tide reader needs a FILE or PORT source")
        self.sensor = sensor
        self.model = model
        self.message_logger = message_logger
        self.water_level_correction = water_level_correction
        self.thread_name = f"metrtgen2-{sensor.section}-file-reader"  # same name for PORT
        if sensor.serial is not None:
            self.join_timeout = sensor.serial.timeout_ms / 1000 + 1
        self._raw_log = RawLogFile(sensor.data_format, sensor.section) if sensor.log_raw else None
        self._parser = None

    def _new_parser(self):
        return PARSERS[self.sensor.data_format](self.water_level_correction, self._baro_pressure_dbar)

    def _baro_pressure_dbar(self) -> float:
        """Calibrated weather pressure hPa/100 if the last weather publication is < 7200 s old, else 0."""
        snap = self.model.snapshot()
        weather, updated = snap.weather, snap.last_weather_update_utc
        if weather is None or weather.pressure is None or updated is None:
            return 0.0
        if (datetime.now(timezone.utc) - updated).total_seconds() >= BARO_MAX_AGE_S:
            return 0.0
        return weather.pressure / 100

    def _consume_line(self, line: str) -> None:
        received_at = datetime.now(timezone.utc)
        self.model.publish_raw_message(line, received_at)  # known defect F1, kept
        self.message_logger.log_raw_message(line, received_at)
        if self._raw_log is not None:
            self._raw_log.write(line)
        record = self._parser.parse_line(line, received_at)
        if record is not None:
            self.model.publish_wave_tide(record)

    def _run(self) -> None:
        try:
            if self.sensor.file is not None:
                self._replay_file()
            else:
                self._read_port()
        except Exception as exc:
            self.model.set_wave_tide_status("error", str(exc))
            self.message_logger.log_transport("error", f"{self.sensor.section}: {exc}")
        else:
            self.model.set_wave_tide_status("stopped")
        finally:
            if self._raw_log is not None:
                self._raw_log.close()

    def _replay_file(self) -> None:
        fs = self.sensor.file
        per_prompt = self.sensor.data_format == "MidasDWR"
        self.model.set_wave_tide_status("connected")
        while not self._stop.is_set():
            self._parser = self._new_parser()  # one parser per replay pass
            waited = False
            with open(fs.path, encoding="utf-8-sig") as f:
                for line in f:
                    line = line.rstrip("\r\n")
                    if not line.strip():
                        continue
                    self._consume_line(line)
                    paced = line.strip().split("\t")[0] == ">" if per_prompt else True
                    if paced:
                        waited = True
                        if self._stop.wait(fs.replay_interval_ms / 1000):
                            return
            if not fs.loop:
                return
            if not waited and self._stop.wait(fs.replay_interval_ms / 1000):  # no paced line: no busy loop
                return

    def _read_port(self) -> None:
        s = self.sensor.serial
        terminator = s.line_terminator.encode(s.encoding)
        port = open_serial(s)
        try:
            self.model.set_wave_tide_status("connected")
            self._parser = self._new_parser()
            while not self._stop.is_set():
                chunk = port.read_until(terminator)
                if chunk:
                    self._consume_line(chunk.decode(s.encoding, errors="replace"))
        finally:
            port.close()
