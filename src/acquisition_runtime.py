"""Sole owner of the model, logger and every sensor reader; weather pipeline (SPEC 2.1-2.3, 3.2, 5.4)."""
from __future__ import annotations

from config import PocSettings
from current_factory import create_current_reader
from message_logger import MessageLogger
from motion_reader import MotionSourceReader
from raw_log_file import RawLogFile
from reader_factory import create_input_reader
from rm_young_calibration import RMYoungCalibrationEngine
from rm_young_parser import RMYoungParser
from rtdatalogger_service import RtDataLoggerService
from shared_model import SharedInputModel
from wave_tide_reader import WaveTideSourceReader

WAVE_TIDE_SECTIONS = frozenset({"tidewave_source", "dwr", "tide"})


class AcquisitionRuntime:
    def __init__(self, settings: PocSettings) -> None:
        self.settings = settings
        self.model = SharedInputModel()
        self.message_logger = MessageLogger(settings.application.capture_directory)
        self._parser = RMYoungParser()
        self._calibration = RMYoungCalibrationEngine()
        self._weather_version = 0
        active = next(s for s in settings.sensors if s.section == settings.sensor.section)
        self._raw_log = RawLogFile(active.data_format, active.section) if active.log_raw else None
        self._reader = create_input_reader(settings, self.model, self.message_logger, self._publish_weather)
        enabled = [s for s in settings.sensors if s.enabled]
        # Wave/Tide construction errors propagate (configuration error aborts startup).
        self._wave_tide_readers = [
            WaveTideSourceReader(s, self.model, self.message_logger, settings.tide_wave.water_level_correction)
            for s in enabled if s.section.casefold() in WAVE_TIDE_SECTIONS]
        self._current_readers = self._build(
            enabled, "current_source", self.model.set_current_status,
            lambda s: create_current_reader(s, settings, self.model, self.message_logger))
        self._motion_readers = self._build(
            enabled, "motion_source", self.model.set_motion_status,
            lambda s: MotionSourceReader(s, self.model, self.message_logger))
        self._rtdatalogger = None  # None = no service (disabled, no [AMOL], or TestMode 2)
        if settings.rtdatalogger is not None and settings.rtdatalogger.enabled:
            service = RtDataLoggerService(settings, self.message_logger, model=self.model)
            self._rtdatalogger = service if service.enabled else None

    @staticmethod
    def _build(sensors, section: str, set_status, factory) -> list:
        """Current/Motion setup errors only mark that domain `error` (SPEC 2.3, 5.4)."""
        readers = []
        for sensor in sensors:
            if sensor.section.casefold() != section:
                continue
            try:
                readers.append(factory(sensor))
            except Exception as exc:
                set_status("error", str(exc))
        return readers

    def start(self) -> None:
        self._reader.start()
        for reader in (*self._wave_tide_readers, *self._current_readers, *self._motion_readers):
            reader.start()
        self._rtdatalogger_call("start")

    def stop(self) -> None:
        self._rtdatalogger_call("stop")
        for reader in (*self._motion_readers, *self._current_readers, *self._wave_tide_readers, self._reader):
            reader.stop()
        if self._raw_log is not None:
            self._raw_log.close()

    def _publish_weather(self, raw: str) -> None:
        if self._raw_log is not None:
            self._raw_log.write(raw)
        self._weather_version += 1
        weather = self._parser.parse(raw, self._weather_version)
        if weather is None:
            return
        s = self.settings
        calibrated = self._calibration.calibrate(weather, s.met_calibration, s.wind_sensor)
        self.model.publish_weather(calibrated)
        self._rtdatalogger_call("observe", weather, calibrated)

    def _rtdatalogger_call(self, method: str, *args) -> None:
        """Guarded service call: RTDataLogger problems never reach acquisition (SPEC 2.5)."""
        service = self._rtdatalogger
        if service is None:
            return
        try:
            getattr(service, method)(*args)
        except Exception as exc:
            self.message_logger.log_transport("rtdatalogger_error", f"{method}: {exc}")
