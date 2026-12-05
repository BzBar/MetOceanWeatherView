"""AcquisitionRuntime lifecycle and offline E2E scenarios S1-S4, S8 (SPEC 2.3, 5.4, 9.5)."""
import json
import tempfile
import threading
import unittest
from configparser import ConfigParser
from functools import partial
from pathlib import Path
from unittest import mock

from acquisition_runtime import AcquisitionRuntime
from config import load_settings
from raw_log_file import RawLogFile
from test_readers import wait_until

ROOT = Path(__file__).resolve().parents[1]
SHIPPED = ROOT / "config" / "metrtgen2.ini"
SVF = ROOT / "data" / "MidasDWR_261102102133_SVF.txt"


class RuntimeBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        patcher = mock.patch("acquisition_runtime.RawLogFile", partial(RawLogFile, directory=self.tmp / "RawData"))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.runtime = None

    def tearDown(self):
        if self.runtime is not None:
            self.runtime.stop()
        leaked = [t for t in threading.enumerate() if t.name.startswith("metrtgen2-") and t.is_alive()]
        self.assertEqual(leaked, [])

    def settings(self, **sections):
        """Shipped INI with temp capture dir and per-section key overrides."""
        parser = ConfigParser(interpolation=None)
        parser.optionxform = str
        parser.read(SHIPPED, encoding="utf-8-sig")
        parser["System"]["CaptureDirectory"] = str(self.tmp / "capture")
        parser["Met_Source"]["FileReadDelay"] = "2000"  # only the first (golden) record within a test
        parser["Current_Source"]["FileReadDelay"] = "300"
        parser["Motion_Source"]["FileReadDelay"] = "300"
        for section, values in sections.items():
            if not parser.has_section(section):
                parser.add_section(section)
            parser[section].update(values)
        path = self.tmp / "metrtgen2.ini"
        with path.open("w") as f:
            parser.write(f)
        return load_settings(path)

    def start(self, settings):
        self.runtime = AcquisitionRuntime(settings)
        self.runtime.start()
        return self.runtime.model

    def events(self):
        path = self.tmp / "capture" / "raw-messages.ndjson"
        return [json.loads(line) for line in path.read_text().splitlines()]


class ScenarioTests(RuntimeBase):
    def test_s1_weather_golden_record(self):
        model = self.start(self.settings())
        self.assertTrue(wait_until(lambda: model.snapshot().weather is not None))
        snap = model.snapshot()
        self.assertEqual(snap.connection_status, "connected")
        self.assertAlmostEqual(snap.weather.pressure, 1018.5235, delta=1e-3)
        self.assertEqual((snap.weather.wind_speed_2, snap.weather.wind_direction_2), (0.0, 0.0))
        self.assertEqual(snap.weather.version, 1)
        self.assertEqual(snap.wave_tide.status, "not_started")  # TideWave_Source DataSource=NONE
        (raw_file,) = (self.tmp / "RawData").glob("RMYoung_*.txt")  # LogRaw=1
        self.assertTrue(raw_file.read_text().startswith("20-06-12 09:22:34"))
        self.assertEqual(self.events()[1]["event_type"], "raw_message")

    def test_s2_current_first_grid_row(self):
        model = self.start(self.settings())
        self.assertTrue(wait_until(lambda: model.snapshot().current.latest is not None))
        cur = model.snapshot().current
        self.assertEqual(cur.status, "connected")
        self.assertEqual(cur.latest.display.grid[0], ("11m", "0.4kts", "126°"))
        self.assertEqual(len(cur.history), 1)

    def test_s3_motion_first_record(self):
        model = self.start(self.settings())
        self.assertTrue(wait_until(lambda: model.snapshot().motion.latest is not None))
        m = model.snapshot().motion
        self.assertEqual(m.status, "connected")
        self.assertEqual((m.latest.heave, m.latest.pitch, m.latest.roll, m.latest.settled), (0.0, -0.41, 1.41, True))
        self.assertGreaterEqual(m.rejected_count, 1)

    def test_s4_wave_without_weather_uses_zero_baro(self):
        unparsable = self.tmp / "met.txt"
        unparsable.write_text("not a weather record\n")
        model = self.start(self.settings(
            Met_Source={"FilePath": str(unparsable)},
            TideWave_Source={"DataSource": "FILE", "FilePath": str(SVF), "FileReadDelay": "1"}))
        self.assertTrue(wait_until(lambda: model.snapshot().wave_tide.latest_wave is not None))
        wt = model.snapshot().wave_tide
        self.assertAlmostEqual(wt.wave_history[0].value("WaterLevel"), 16.851090094574413, delta=1e-9)
        self.assertIsNone(model.snapshot().weather)
        names = {t.name for t in threading.enumerate()}
        self.assertIn("metrtgen2-TideWave_Source-file-reader", names)

    def test_s8_missing_weather_file_errors_without_retry(self):
        met = self.tmp / "met.txt"
        met.write_text("20-06-12 09:22:34 008.8 255.8 007.7 006.0 236.0 005.8 029.5 067.0 1006.0 000.0\n")
        settings = self.settings(Met_Source={"FilePath": str(met), "FileReadDelay": "1"})
        met.unlink()
        model = self.start(settings)
        self.assertTrue(wait_until(lambda: not self.runtime._reader._thread.is_alive()))
        snap = model.snapshot()
        self.assertEqual(snap.connection_status, "error")
        self.assertIn("met.txt", snap.last_error)
        self.assertTrue(wait_until(lambda: model.snapshot().current.latest is not None))
        self.assertEqual(model.snapshot().current.status, "connected")
        self.assertEqual(model.snapshot().connection_status, "error")


class LifecycleTests(RuntimeBase):
    def test_threads_are_named_daemons_and_stop_cleanly(self):
        model = self.start(self.settings())
        threads = {t.name: t for t in threading.enumerate() if t.name.startswith("metrtgen2-")}
        self.assertEqual(set(threads), {"metrtgen2-input-reader", "metrtgen2-current-reader",
                                        "metrtgen2-motion-reader"})
        self.assertTrue(all(t.daemon for t in threads.values()))
        self.runtime.stop()
        self.assertFalse(any(t.is_alive() for t in threads.values()))
        snap = model.snapshot()
        self.assertEqual((snap.connection_status, snap.current.status, snap.motion.status),
                         ("stopped", "stopped", "stopped"))

    def test_start_and_stop_order(self):
        self.runtime = AcquisitionRuntime(self.settings(
            TideWave_Source={"DataSource": "FILE", "FilePath": str(SVF), "FileReadDelay": "1"}))
        calls = mock.Mock()
        rt = self.runtime
        rt._reader = calls.weather
        rt._wave_tide_readers = [calls.wave_tide]
        rt._current_readers = [calls.current]
        rt._motion_readers = [calls.motion]
        rt._rtdatalogger = calls.rtdatalogger
        rt.start()
        rt.stop()
        self.assertEqual([c[0] for c in calls.mock_calls], [
            "weather.start", "wave_tide.start", "current.start", "motion.start", "rtdatalogger.start",
            "rtdatalogger.stop", "motion.stop", "current.stop", "wave_tide.stop", "weather.stop"])

    def test_current_and_motion_setup_errors_are_contained(self):
        model = self.start(self.settings(Current_Source={"DataFormat": "WORKHORSE"},
                                         Motion_Source={"DataFormat": "TSS3"}))
        snap = model.snapshot()
        self.assertEqual(snap.current.status, "error")
        self.assertIn("WORKHORSE", snap.current.error)
        self.assertEqual(snap.motion.status, "error")
        self.assertTrue(wait_until(lambda: model.snapshot().weather is not None))

    def test_wave_tide_setup_error_propagates(self):
        settings = self.settings(DWR={"DataSource": "FILE", "DataFormat": "SBE26PLUS", "FilePath": str(SVF)})
        with self.assertRaises(ValueError):
            AcquisitionRuntime(settings)

    def test_rtdatalogger_hook_observes_and_contains_errors(self):
        settings = self.settings()
        self.assertIsNone(settings.rtdatalogger)
        self.runtime = AcquisitionRuntime(settings)
        self.assertIsNone(self.runtime._rtdatalogger)
        self.runtime._rtdatalogger_call("observe", None, None)  # no service: no-op
        service = mock.Mock()
        service.start.side_effect = RuntimeError("dll missing")
        self.runtime._rtdatalogger = service
        self.runtime.start()
        self.assertTrue(wait_until(lambda: service.observe.called))
        raw, calibrated = service.observe.call_args.args
        self.assertEqual(raw.pressure, 1006.0)
        self.assertAlmostEqual(calibrated.pressure, 1018.5235, delta=1e-3)
        errors = [e for e in self.events() if e.get("state") == "rtdatalogger_error"]
        self.assertEqual(errors[0]["detail"], "start: dll missing")

    def test_s6_non_test_url_blocks_service_acquisition_unaffected(self):
        rtl = {"Enabled": "1", "DllFolder": str(self.tmp / "dll"), "LoggingDir": str(self.tmp / "logs")}
        model = self.start(self.settings(RTDataLogger=rtl, AMOL={"WebSvcURL": "https://meto-api-prod.invalid"}))
        service = self.runtime._rtdatalogger
        self.assertIsNotNone(service)
        self.assertTrue(wait_until(lambda: service.state == "BLOCKED"))
        self.assertTrue(wait_until(lambda: model.snapshot().weather is not None))
        (blocked,) = [e for e in self.events() if e.get("state") == "rtdatalogger_blocked"]
        self.assertIn("not the TEST host", blocked["detail"])
        self.assertIsNone(service._adapter)  # nothing constructed
        self.assertFalse((self.tmp / "logs").exists())

    def test_rtdatalogger_disabled_or_test_mode_2_builds_no_service(self):
        rtl = {"Enabled": "1", "DllFolder": str(self.tmp / "dll"), "LoggingDir": str(self.tmp / "logs")}
        self.assertIsNone(AcquisitionRuntime(self.settings(RTDataLogger=rtl, AMOL={"TestMode": "2"}))._rtdatalogger)
        self.assertIsNone(AcquisitionRuntime(self.settings(RTDataLogger={"Enabled": "0"}))._rtdatalogger)

    def test_unparsable_weather_still_counts_version(self):
        self.runtime = AcquisitionRuntime(self.settings())
        self.runtime._publish_weather("garbage")
        self.runtime._publish_weather("20-06-12 09:22:34 008.8 255.8 007.7 006.0 236.0 005.8 029.5 067.0 1006.0 000.0")
        self.assertEqual(self.runtime.model.snapshot().weather.version, 2)


if __name__ == "__main__":
    unittest.main()
