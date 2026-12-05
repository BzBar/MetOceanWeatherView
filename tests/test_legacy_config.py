"""The congfit samples load through the Gen2 loader (SPEC 5.1, 9.6-1)."""
import tempfile
import unittest
from pathlib import Path

from config import PROJECT_ROOT, ConfigurationError, load_settings

CONGFIT = PROJECT_ROOT / "congfit"

# Legacy MetOceanRT.ini has no [System]; Gen2 requires it, so the test adds one.
SYSTEM = """\
[System]
Mode = test_site
InputMode = Port
CaptureDirectory = data\\capture
SharedReportDirectory = reports
ActiveSensor = Met_Source
DashboardPort = 8501
DashboardRefreshSeconds = 1
DashboardDebug = 0
DevelopmentBindAddress = 127.0.0.1
TestSiteBindAddress = 192.168.0.154

"""


class LegacyIniTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def load_legacy(self, transform=lambda t: t):
        text = (CONGFIT / "MetOceanRT_Legacy_ini.txt").read_text(encoding="utf-8-sig")
        path = Path(self._tmp.name) / "MetOceanRT.ini"
        path.write_text(SYSTEM + transform(text), encoding="utf-8")
        return load_settings(path)

    def test_legacy_sample_loads(self):
        s = self.load_legacy()
        self.assertEqual(s.serial.port, "COM3")
        self.assertEqual(s.serial.baud_rate, 9600)
        self.assertEqual(s.serial.parity, "N")
        self.assertEqual(s.dashboard.bind_address, "192.168.0.154")
        self.assertEqual(s.amol.location_id, 61)
        self.assertEqual(s.amol.location_short_name, "BUK")
        self.assertIsNone(s.rtdatalogger)
        self.assertEqual(len(s.sensors), 6)
        by = {x.section: x for x in s.sensors}
        self.assertEqual(by["Current_Source"].serial.port, "COM4")
        self.assertFalse(by["Nav_Source"].enabled)
        self.assertEqual(s.adcp.number_of_bins, 30)

    def test_legacy_rejects_invalid_values(self):
        for old, new, fragment in (
            ("DataSource = PORT", "DataSource = SERIAL", "DataSource must be 'File', 'Port' or 'NONE'"),
            ("ComPortParity = 0", "ComPortParity = 9", "parity"),
            ("ComPortBaud = 9600", "ComPortBaud = -1", "baud"),
            ("ComPortStopBits = 1", "ComPortStopBits = 0", "stop bits"),
        ):
            with self.subTest(new), self.assertRaises(ConfigurationError) as ctx:
                self.load_legacy(lambda t: t.replace(old, new, 1))
            self.assertIn(fragment, str(ctx.exception))

    def test_legacy_without_system_rejected(self):
        with self.assertRaises(ConfigurationError):
            load_settings(CONGFIT / "MetOceanRT_Legacy_ini.txt")

    def test_gen2_dev_sample_loads(self):
        s = load_settings(CONGFIT / "MetOceanRT_Gen2_dev.txt")
        self.assertEqual(s.sensor.section, "RMYoung")
        self.assertEqual(s.sensor.name, "RM Young weather station")
        self.assertEqual(s.file.path, PROJECT_ROOT / "data" / "RMYoung_2.txt")
        self.assertEqual(s.file.replay_interval_ms, 1000)
        self.assertFalse(s.file.loop)
        by = {x.section: x for x in s.sensors}
        self.assertEqual(by["Motion_Source"].serial.port, "COM5")
        self.assertEqual(by["Motion_Source"].serial.parity, "E")

    def test_gen2_new_sample_loads(self):
        s = load_settings(CONGFIT / "MetOceanRT_Gen2_new.txt")
        self.assertEqual(s.serial.port, "COM3")
        self.assertEqual(s.sensor.freshness_threshold_seconds, 5.0)
        self.assertFalse(s.rtdatalogger.enabled)
        self.assertEqual(s.amol.location_id, 900)


if __name__ == "__main__":
    unittest.main()
