"""RtDataLoggerService (SPEC 3.5, 8.3, 8.4, 9.5 S5/S6) with a fake adapter and fake model.

Real DLL output is Windows-deferred (T20): S5 with the real DLL and S7 (`Buffer_<Type>.txt`).
"""
import json
import math
import tempfile
import time
import unittest
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from config import AmolConfig, CalibrationChannel, MetCalibrationConfig, RTDataLoggerConfig, TideWaveConfig
from current_adcp import CurrentBin, CurrentProfileRecord, DataFormat
from message_logger import MessageLogger
from rtdatalogger_gate import GateResult, METOCEANRT_CLIENT_ID
from rtdatalogger_service import RtDataLoggerService
from test_readers import wait_until
from wave_tide import WaveTideField, WaveTideRecord
from weather_snapshot import WeatherSnapshot

ON, OFF = CalibrationChannel(enabled=True), CalibrationChannel(enabled=False)
CAL = MetCalibrationConfig(wind_speed_1=ON, wind_direction_1=ON, wind_speed_2=ON, wind_direction_2=ON,
                           temperature=ON, humidity=OFF, pressure=ON, rainfall=OFF)
AMOL = AmolConfig(test_mode=0, logging_mode=5, met_ocean_version="4.0.0.0", location_id=900,
                  web_svc_url="https://api-test.example.invalid")
NOW = datetime(2026, 11, 5, 9, 36, 48, 123456)
RAW = WeatherSnapshot(observed_at=datetime(2020, 1, 1), version=1, wind_speed_1=5.8, wind_direction_1=264.9,
                      wind_gust_1=8.7, wind_speed_2=6.2, wind_direction_2=235.8, wind_gust_2=6.7,
                      temperature=29.5, humidity=None, pressure=None, rainfall=None, raw_message="r")
CAL_W = replace(RAW, humidity=0.0, pressure=0.0, rainfall=0.0)  # calibration zeroes missing values
PASS = GateResult(True, [])
WAVE_VALUES = dict(WaterLevel=7.046336, SigWaveHeight=0.559877, MaxWaveHeight=0.976043, ETAMin=0.466275,
                   ETAMax=0.373821, MeanWavePeriod=4.086143, ZeroUpPeriod=4.011902, SpecPeakPeriod=4.063492,
                   SigPeriod=4.266667, Energy=199.161179, PeakFrequency=0.203125, PeakDirection=293,
                   MeanDirection=244)


def record(kind, at=NOW, **values):
    return WaveTideRecord(kind, "MidasDWR", at, tuple(WaveTideField(k, v, None) for k, v in values.items()))


def wave(**kw):
    return record("wave", **{**WAVE_VALUES, **kw})


def tide(depth):
    return record("tide", Depth=depth, DepthSD=0.030861, Temperature=29.756, TemperatureSD=0.006)


class FakeAdapter:
    def __init__(self, start_ok=True, invoke_ok=True):
        self.start_ok, self.invoke_ok = start_ok, invoke_ok
        self.calls, self.started, self.stopped = [], 0, 0

    def start(self):
        self.started += 1
        return self.start_ok

    def invoke(self, method, *args):
        self.calls.append((method, *args))
        if isinstance(self.invoke_ok, Exception):
            raise self.invoke_ok
        return self.invoke_ok

    def stop(self):
        self.stopped += 1


class FakeModel:
    def __init__(self):
        self.current_latest = None
        self.waves, self.tides = (), ()

    def snapshot(self):
        return SimpleNamespace(current=SimpleNamespace(latest=self.current_latest),
                               wave_tide=SimpleNamespace(wave_history=self.waves, tide_history=self.tides))


class ServiceBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.logger = MessageLogger(self.tmp / "capture")
        self.model = FakeModel()
        self.adapter = FakeAdapter()
        self.factory = mock.Mock(return_value=self.adapter)
        self.services = []

    def tearDown(self):
        for s in self.services:
            s.stop(timeout=2.0)

    def settings(self, amol=AMOL, enabled=True):
        return SimpleNamespace(amol=amol, met_calibration=CAL, tide_wave=TideWaveConfig(head_depth=4.27),
                               rtdatalogger=RTDataLoggerConfig(enabled, self.tmp / "dll", self.tmp / "logs"))

    def service(self, settings=None, interval=3600.0, gate=lambda *a: PASS, factory="fake"):
        s = RtDataLoggerService(settings or self.settings(), self.logger, model=self.model,
                                interval_seconds=interval, gate_check=gate, now=lambda: NOW,
                                adapter_factory=self.factory if factory == "fake" else factory)
        self.services.append(s)
        return s

    def running(self, **kw):
        s = self.service(**kw)
        s.start()
        self.assertTrue(wait_until(lambda: s.state == "RUNNING"), s.state)
        return s

    def events(self, state):
        lines = (self.tmp / "capture" / "raw-messages.ndjson").read_text().splitlines()
        return [e for e in map(json.loads, lines) if e.get("state") == state]

    def sent(self, method):
        return [c[1] for c in self.adapter.calls if c[0] == method]


class LifecycleTests(ServiceBase):
    def test_enabled_needs_opt_in_amol_and_test_mode_0_or_1(self):
        self.assertTrue(self.service().enabled)
        self.assertTrue(self.service(self.settings(replace(AMOL, test_mode=1))).enabled)
        self.assertFalse(self.service(self.settings(replace(AMOL, test_mode=2))).enabled)
        self.assertFalse(self.service(self.settings(None)).enabled)
        self.assertFalse(self.service(self.settings(enabled=False)).enabled)
        self.assertFalse(self.service(SimpleNamespace(amol=AMOL, rtdatalogger=None)).enabled)
        off = self.service(self.settings(enabled=False))
        off.start()
        self.assertEqual(off.state, "OFF")
        self.factory.assert_not_called()

    def test_s6_blocked_by_real_gate_nothing_constructed(self):
        from rtdatalogger_gate import evaluate_gate
        s = self.service(self.settings(replace(AMOL, web_svc_url="https://meto-api-prod.invalid")),
                         gate=evaluate_gate)
        s.start()
        self.assertTrue(wait_until(lambda: s.state == "BLOCKED"))
        (event,) = self.events("rtdatalogger_blocked")
        self.assertIn("not the TEST host", event["detail"])
        self.assertIn("RTDataLogger4.dll missing", event["detail"])
        self.factory.assert_not_called()
        s.observe(RAW, CAL_W)  # ignored, no error
        self.assertEqual(self.adapter.calls, [])

    def test_gate_exception_is_blocked_not_stuck(self):
        s = self.service(gate=mock.Mock(side_effect=ValueError("Invalid IPv6 URL")))
        s.start()
        self.assertTrue(wait_until(lambda: s.state == "BLOCKED"))
        (event,) = self.events("rtdatalogger_blocked")
        self.assertIn("Invalid IPv6 URL", event["detail"])
        self.factory.assert_not_called()

    def test_gate_receives_config_and_client_guid(self):
        gate = mock.Mock(return_value=PASS)
        self.running(gate=gate)
        rtl = self.settings().rtdatalogger
        gate.assert_called_once_with(True, AMOL, METOCEANRT_CLIENT_ID, rtl.dll_folder, rtl.logging_dir)
        self.factory.assert_called_once()

    def test_start_never_blocks_and_worker_is_named_daemon(self):
        import threading
        release = threading.Event()
        slow = FakeAdapter()
        slow.start = lambda: release.wait(5) or True
        s = self.service(factory=lambda settings: slow)
        began = time.monotonic()
        s.start()
        self.assertLess(time.monotonic() - began, 0.5)
        self.assertEqual(s.state, "STARTING")
        worker = next(t for t in threading.enumerate() if t.name == "RTDataLogger service")
        self.assertTrue(worker.daemon)
        s.observe(RAW, CAL_W)  # accepted while STARTING
        release.set()
        self.assertTrue(wait_until(lambda: s.state == "RUNNING"))
        s._tick_met()
        self.assertEqual(len([c for c in slow.calls if c[0] == "LogMetData"]), 1)

    def test_adapter_start_failure_is_failed_and_logged(self):
        self.adapter.start_ok = False
        s = self.service()
        s.start()
        self.assertTrue(wait_until(lambda: s.state == "FAILED"))
        self.assertTrue(self.events("rtdatalogger_error"))
        self.assertIsNotNone(s.last_error)
        s.observe(RAW, CAL_W)

    def test_factory_exception_is_failed(self):
        s = self.service(factory=mock.Mock(side_effect=RuntimeError("pythonnet missing")))
        s.start()
        self.assertTrue(wait_until(lambda: s.state == "FAILED"))
        self.assertIn("pythonnet missing", s.last_error)

    def test_stop_within_timeout_stops_adapter(self):
        s = self.running()
        began = time.monotonic()
        s.stop(timeout=2.0)
        self.assertLess(time.monotonic() - began, 1.0)
        self.assertEqual((s.state, self.adapter.stopped), ("STOPPED", 1))
        s.observe(RAW, CAL_W)  # ignored after stop

    def test_interval_loop_ticks(self):
        self.running(interval=0.02).observe(RAW, CAL_W)
        self.assertTrue(wait_until(lambda: self.sent("LogMetData")))


class CadenceTests(ServiceBase):
    def test_met_one_per_non_empty_interval_local_stamp_pressure_flag(self):
        s = self.running()
        s._tick_met()  # empty minute skipped
        s.observe(RAW, CAL_W)
        s._tick_met()
        s._tick_met()  # empty again
        self.assertEqual(self.sent("LogMetData"), ["2026-11-05 09:36:48,29.5,NULL,NULL,NULL,5.8,264.9,8.7,6.2,235.8,6.7"])
        s.observe(replace(RAW, pressure=1008.0), replace(CAL_W, pressure=1018.5))
        s._tick_met()
        self.assertEqual(self.sent("LogMetData")[1].split(",")[2], "1018.5")

    def test_current_once_per_new_received_at(self):
        s = self.running()
        s._tick_current()  # nothing yet
        profile = CurrentProfileRecord(DataFormat.AWAC, None, None, (CurrentBin(10.8, 0.094, 264.6, 0, 30.17),))
        self.model.current_latest = SimpleNamespace(record=profile, received_at=datetime(2026, 1, 1, 0, 0, 1))
        s._tick_current()
        s._tick_current()
        self.assertEqual(self.sent("LogCurrentData"), ["2026-11-05 09:36:48,10.80,31,30.17,0.09,265;"])
        self.model.current_latest = SimpleNamespace(record=profile, received_at=datetime(2026, 1, 1, 0, 0, 2))
        s._tick_current()
        self.assertEqual(len(self.sent("LogCurrentData")), 2)

    def test_each_new_valid_wave_and_tide_once_invalid_skipped_forever(self):
        s = self.running()
        good, bad = wave(), wave(MeanWavePeriod=math.nan)
        t_good, t_bad = tide(7.016551), tide(math.nan)
        self.model.waves, self.model.tides = (good, bad), (t_good, t_bad)
        s._tick_wave_tide()
        s._tick_wave_tide()
        self.assertEqual(self.sent("LogWaveData"), [
            "2026-11-05 09:36:48,4.27,7.046336,0.559877,0.976043,0.466275,0.373821,4.086143,4.011902,"
            "4.063492,4.266667,199.161179,0.203125,293,244"])
        self.assertEqual(self.sent("LogTideData"), [
            "2026-11-05 09:36:48,4.27,7.016551,0.030861,29.756000,0.006000,NULL,NULL,NULL,NULL"])
        # history cap drops old records from the front: only the genuinely new ones are sent
        new_wave, new_tide = wave(), tide(-0.5)
        self.model.waves, self.model.tides = (bad, new_wave), (t_bad, new_tide)
        s._tick_wave_tide()
        self.assertEqual(len(self.sent("LogWaveData")), 2)
        self.assertEqual(self.sent("LogTideData")[1].split(",")[2], "-0.500000")  # Depth keeps negatives

    def test_motion_never_sent(self):
        s = self.running()
        s.observe(RAW, CAL_W)
        self.model.waves, self.model.tides = (wave(),), (tide(1.0),)
        s._tick()
        self.assertEqual({c[0] for c in self.adapter.calls}, {"LogMetData", "LogWaveData", "LogTideData"})


class ContainmentTests(ServiceBase):
    def test_invoke_false_logged_not_retried(self):
        self.adapter.invoke_ok = False
        s = self.running()
        s.observe(RAW, CAL_W)
        s._tick()
        s._tick()
        self.assertEqual(len(self.sent("LogMetData")), 1)
        self.assertIn("LogMetData", self.events("rtdatalogger_error")[0]["detail"])
        self.assertEqual(s.state, "RUNNING")

    def test_adapter_exception_contained(self):
        self.adapter.invoke_ok = RuntimeError("dll exploded")
        s = self.running()
        self.model.waves, self.model.tides = (wave(),), (tide(1.0),)
        s._tick()
        self.assertEqual(len(self.adapter.calls), 2)  # tide still attempted after wave failed
        self.assertEqual(len(self.events("rtdatalogger_error")), 2)

    def test_formatter_exception_contained_per_record(self):
        s = self.running()
        s.observe(RAW, CAL_W)
        self.model.waves = (wave(PeakDirection=math.inf), wave())  # round(inf) -> OverflowError
        s._tick()
        self.assertEqual(len(self.sent("LogWaveData")), 1)
        self.assertIn("OverflowError", self.events("rtdatalogger_error")[0]["detail"])
        self.assertEqual(len(self.sent("LogMetData")), 1)


class TestMode1FileTests(ServiceBase):
    def test_s5_default_factory_writes_daily_files_without_gate_or_network(self):
        gate = mock.Mock(return_value=GateResult(False, ["must not run"]))
        s = self.service(self.settings(replace(AMOL, test_mode=1, web_svc_url="https://example.invalid")),
                         gate=gate, factory=None)
        s.start()
        self.assertTrue(wait_until(lambda: s.state == "RUNNING"))
        gate.assert_not_called()
        s.observe(RAW, CAL_W)
        profile = CurrentProfileRecord(DataFormat.AWAC, None, None,
                                       (CurrentBin(10.8, 0.094, 264.6, 0, 30.17), CurrentBin(12.8, 0.5, 131, 0, None)))
        self.model.current_latest = SimpleNamespace(record=profile, received_at=NOW)
        s._tick()
        logs = self.tmp / "logs"
        self.assertEqual((logs / "261105_MetData.txt").read_bytes(),
                         b"2026-11-05 09:36:48,29.5,NULL,NULL,NULL,5.8,264.9,8.7,6.2,235.8,6.7\r\n")
        self.assertEqual((logs / "261105_CurrentData.txt").read_bytes(),
                         b"2026-11-05 09:36:48,10.80,31,30.17,0.09,265\r\n"
                         b"2026-11-05 09:36:48,12.80,31,NULL,0.50,131\r\n")


if __name__ == "__main__":
    unittest.main()
