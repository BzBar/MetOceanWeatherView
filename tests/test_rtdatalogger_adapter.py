"""RtDataLoggerAdapter + host loader with a fake .NET-like type (SPEC 8.1, 8.2). Real DLL: Windows (T20)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import rtdatalogger_host
from rtdatalogger_adapter import RtDataLoggerAdapter


class FakeLogData:
    """Records property sets and calls in order like pythonnet's LogData wrapper."""
    instances = []

    def __init__(self):
        object.__setattr__(self, "events", [])
        FakeLogData.instances.append(self)

    def __setattr__(self, name, value):
        self.events.append((name, value))

    def LogMetData(self, s):
        self.events.append(("LogMetData", s))

    def LogTideData(self, s):
        raise RuntimeError("boom")

    def Dispose(self):
        self.events.append(("Dispose",))
        raise AttributeError("NullReferenceException: AIS timers")  # real DLL throws here (SPEC 8.1)


class Clock:
    def __init__(self):
        self.now, self.slept = 100.0, []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


class AdapterTests(unittest.TestCase):
    def setUp(self):
        FakeLogData.instances = []
        self.clock = Clock()

    def adapter(self, loader=lambda folder: FakeLogData, folder="dll"):
        return RtDataLoggerAdapter(folder, "https://api-test.example.invalid", "GUID", 900, "4.0.0.0",
                                   Path("logs"), 5, type_loader=loader, create=lambda t: t(),
                                   to_log_mode=lambda t, m: ("enumLogMode", m),
                                   clock=self.clock, sleep=self.clock.sleep)

    def test_start_sets_properties_in_spec_order(self):
        a = self.adapter()
        self.assertEqual(a.state, "STOPPED")
        self.assertTrue(a.start())
        self.assertEqual(a.state, "READY")
        self.assertEqual(FakeLogData.instances[0].events, [
            ("WebSvcURL", "https://api-test.example.invalid"), ("ClientID", "GUID"),
            ("LocationID", 900), ("LoggingMode", ("enumLogMode", 5)), ("MetOceanVersion", "4.0.0.0"),
            ("LoggingDir", "logs")])

    def test_start_failure_never_raises(self):
        a = self.adapter(loader=mock.Mock(side_effect=FileNotFoundError("RTDataLogger4.dll missing")))
        self.assertFalse(a.start())
        self.assertEqual(a.state, "FAILED")
        self.assertIn("RTDataLogger4.dll", a.last_error)
        self.assertFalse(a.invoke("LogMetData", "x"))

    def test_disabled_without_folder(self):
        a = self.adapter(folder=None)
        self.assertEqual(a.state, "DISABLED")
        self.assertFalse(a.start())

    def test_invoke_returns_bool_and_never_raises(self):
        a = self.adapter()
        self.assertFalse(a.invoke("LogMetData", "x"))  # not started
        a.start()
        self.assertTrue(a.invoke("LogMetData", "payload"))
        self.assertEqual(FakeLogData.instances[0].events[-1], ("LogMetData", "payload"))
        self.assertEqual(a.last_invoke, 100.0)
        self.assertFalse(a.invoke("LogTideData", "x"))
        self.assertFalse(a.invoke("NoSuchMethod", "x"))
        self.assertIn("NoSuchMethod", a.last_error)

    def test_stop_sleeps_remaining_grace_then_disposes_once(self):
        a = self.adapter()
        a.start()
        a.invoke("LogMetData", "x")
        self.clock.now += 4.0
        a.stop()  # Dispose raises; swallowed
        a.stop()
        self.assertEqual(self.clock.slept, [11.0])
        self.assertEqual(FakeLogData.instances[0].events.count(("Dispose",)), 1)
        self.assertEqual(a.state, "STOPPED")

    def test_stop_without_recent_invoke_does_not_sleep(self):
        a = self.adapter()
        a.start()
        a.stop()
        a.start()
        a.invoke("LogMetData", "x")
        self.clock.now += 20.0
        a.stop(grace=15.0)
        self.assertEqual(self.clock.slept, [])


class HostTests(unittest.TestCase):
    def test_missing_files_raise_before_pythonnet(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(FileNotFoundError, "RTDataLogger4.dll"):
                rtdatalogger_host.load_logdata_type(tmp)
            (Path(tmp) / "RTDataLogger4.dll").write_bytes(b"")
            with self.assertRaisesRegex(FileNotFoundError, "host.config"):
                rtdatalogger_host.load_logdata_type(tmp)

    def test_pythonnet_unavailable_is_a_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("RTDataLogger4.dll", "host.config"):
                (Path(tmp) / name).write_bytes(b"")
            with mock.patch.dict("sys.modules", {"pythonnet": None}):
                with self.assertRaisesRegex(RuntimeError, "pythonnet"):
                    rtdatalogger_host.load_logdata_type(tmp)


if __name__ == "__main__":
    unittest.main()
