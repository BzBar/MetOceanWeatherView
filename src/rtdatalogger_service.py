"""RTDataLogger transmission service: gate, adapter lifecycle and 60 s ticks (SPEC 3.5, 8.3, 8.4).

Python keeps no queue and never retries (SPEC 2.7 constraint 5); buffering belongs to the DLL.
"""
from __future__ import annotations

import math
import threading
from datetime import datetime
from pathlib import Path

from met_minute_collector import MetMinuteCollector
from rtdatalogger_adapter import RtDataLoggerAdapter
from rtdatalogger_current_payload import format_current_datagram
from rtdatalogger_gate import METOCEANRT_CLIENT_ID, evaluate_gate
from rtdatalogger_met_payload import format_met_datagram
from rtdatalogger_wavetide_payload import format_tide_datagram, format_wave_datagram
from wave_tide import verify_wave


def _new_since(history, last) -> tuple:
    """Records after `last` (by identity), so history caps never cause resends."""
    for i in range(len(history) - 1, -1, -1):
        if history[i] is last:
            return history[i + 1:]
    return tuple(history)


class _TestModeFileSink:
    """TestMode 1 (SPEC 8.3.6): `<LoggingDir>/<yymmdd>_<Kind>.txt`, one line per `;` row, no network."""

    def __init__(self, logging_dir, now) -> None:
        self._dir, self._now = Path(logging_dir), now

    def start(self) -> bool:
        self._dir.mkdir(parents=True, exist_ok=True)
        return True

    def invoke(self, method: str, datagram: str) -> bool:
        path = self._dir / f"{self._now():%y%m%d}_{method.removeprefix('Log')}.txt"
        with path.open("a", encoding="ascii", newline="\r\n") as f:
            f.writelines(row + "\n" for row in datagram.rstrip(";").split(";"))
        return True

    def stop(self) -> None:
        pass


class RtDataLoggerService:
    def __init__(self, settings, message_logger, *, model, interval_seconds=60.0, adapter_factory=None,
                 gate_check=evaluate_gate, now=datetime.now) -> None:
        self.settings = settings
        self._logger = message_logger
        self._model = model
        self._interval = interval_seconds
        self._adapter_factory = adapter_factory or self._default_adapter
        self._gate_check = gate_check
        self._now = now
        rtl, amol = settings.rtdatalogger, settings.amol
        self.enabled = bool(rtl is not None and rtl.enabled and amol is not None and amol.test_mode in (0, 1))
        self.state = "OFF"
        self.last_error = None
        self._collector = MetMinuteCollector()
        self._collector_lock = threading.Lock()  # observe on reader thread, take on worker
        self._stop_event = threading.Event()
        self._thread = None
        self._adapter = None
        self._last_current = None
        self._last_wave = self._last_tide = None

    def _default_adapter(self, settings):
        rtl, amol = settings.rtdatalogger, settings.amol
        if amol.test_mode == 1:
            return _TestModeFileSink(rtl.logging_dir, self._now)
        return RtDataLoggerAdapter(rtl.dll_folder, amol.web_svc_url, METOCEANRT_CLIENT_ID, amol.location_id,
                                   amol.met_ocean_version, rtl.logging_dir, amol.logging_mode)

    # --- lifecycle ---
    def start(self) -> None:
        if not self.enabled or self._thread is not None:
            return
        self.state = "STARTING"
        self._thread = threading.Thread(target=self._run, name="RTDataLogger service", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 25.0) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout)
        if self.state in ("STARTING", "RUNNING"):
            self.state = "STOPPED"

    def observe(self, raw, calibrated) -> None:
        if self.state not in ("STARTING", "RUNNING"):
            return
        with self._collector_lock:
            self._collector.observe(raw, calibrated)

    def _run(self) -> None:
        rtl, amol = self.settings.rtdatalogger, self.settings.amol
        if amol.test_mode == 0:  # only the network mode is gated (SPEC 8.4)
            try:
                result = self._gate_check(rtl.enabled, amol, METOCEANRT_CLIENT_ID, rtl.dll_folder, rtl.logging_dir)
                reasons = [] if result.passed is True else list(result.reasons) or ["gate did not pass"]
            except Exception as exc:  # fail closed: a crashing gate is a block, never a stuck STARTING
                reasons = [f"gate check failed: {type(exc).__name__}: {exc}"]
            if reasons:
                self.last_error = "; ".join(reasons)
                self._logger.log_transport("rtdatalogger_blocked", self.last_error)
                self.state = "BLOCKED"
                return
        try:
            adapter = self._adapter_factory(self.settings)
            ok = adapter.start()
            detail = getattr(adapter, "last_error", None) or "adapter start returned False"
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        if not ok:
            self._error(f"start: {detail}")
            self.state = "FAILED"
            return
        self._adapter = adapter
        if not self._stop_event.is_set():
            self.state = "RUNNING"
        try:
            while not self._stop_event.wait(self._interval):
                self._tick()
        finally:
            adapter.stop()  # grace sleep runs here, inside stop(timeout)
            self.state = "STOPPED"

    # --- ticks ---
    def _tick(self) -> None:
        for tick in (self._tick_met, self._tick_current, self._tick_wave_tide):
            try:
                tick()
            except Exception as exc:
                self._error(f"{tick.__name__}: {type(exc).__name__}: {exc}")

    def _stamp(self) -> datetime:
        return self._now().replace(microsecond=0)  # local time at logging, not sensor time

    def _tick_met(self) -> None:
        stamp = self._stamp()
        with self._collector_lock:
            if self._collector.sample_count == 0:
                return  # empty minutes are skipped
            summary = self._collector.take(stamp)
        self._send("LogMetData", lambda: format_met_datagram(
            summary, self.settings.met_calibration, self._version, summary.pressure_available))

    def _tick_current(self) -> None:
        latest = self._model.snapshot().current.latest
        if latest is None or latest.received_at == self._last_current:
            return
        self._last_current = latest.received_at
        self._send("LogCurrentData", lambda: format_current_datagram(latest.record, self._stamp(), self._version))

    def _tick_wave_tide(self) -> None:
        snap = self._model.snapshot().wave_tide
        depth = self.settings.tide_wave.head_depth
        for record in _new_since(snap.wave_history, self._last_wave):
            self._last_wave = record  # marked before sending: invalid or failed records are never resent
            if self._safe(verify_wave, record):
                self._send("LogWaveData",
                           lambda: format_wave_datagram(record, self._stamp(), depth, self._version))
        for record in _new_since(snap.tide_history, self._last_tide):
            self._last_tide = record
            value = record.value("Depth")
            if value is not None and math.isfinite(value):
                self._send("LogTideData",
                           lambda: format_tide_datagram(record, self._stamp(), depth, self._version))

    @property
    def _version(self) -> str:
        return self.settings.amol.met_ocean_version

    def _safe(self, check, record) -> bool:
        try:
            return check(record)
        except Exception as exc:
            self._error(f"{check.__name__}: {type(exc).__name__}: {exc}")
            return False

    def _send(self, method: str, build) -> None:
        """Format and invoke once; any failure is logged as rtdatalogger_error and not retried."""
        try:
            ok = self._adapter.invoke(method, build())
            detail = f"{method}: invoke returned False"
        except Exception as exc:
            ok, detail = False, f"{method}: {type(exc).__name__}: {exc}"
        if not ok:
            self._error(detail)

    def _error(self, detail: str) -> None:
        self.last_error = detail
        self._logger.log_transport("rtdatalogger_error", detail)
