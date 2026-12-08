"""Config loader tests (SPEC 5, 9.2, 9.6-1)."""
import tempfile
from configparser import ConfigParser
import textwrap
import unittest
from pathlib import Path

from config import PROJECT_ROOT, ConfigurationError, SensorConfig, load_settings

SHIPPED = PROJECT_ROOT / "config" / "metrtgen2.ini"

SYSTEM = """\
[System]
Mode = development
InputMode = File
CaptureDirectory = data\\capture
SharedReportDirectory = reports
ActiveSensor = Met_Source
DashboardPort = 8501
DashboardRefreshSeconds = 1
DashboardDebug = 0
DevelopmentBindAddress = 127.0.0.1
TestSiteBindAddress = 192.168.0.154
"""

PORT_SOURCE = """\
[Met_Source]
DataSource = PORT
DataFormat = RMYoung
ComPortNo = 3
ComPortBaud = 9600
ComPortParity = 0
ComPortBitLength = 8
ComPortStopBits = 1
"""


class TempIni:
    """Write an INI into a temp dir and load it."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, text, name="test.ini"):
        path = self.tmp / name
        path.write_text(textwrap.dedent(text), encoding="utf-8")
        return path

    def load(self, text):
        return load_settings(self.write(text))

    def assertRejected(self, text, fragment):
        with self.assertRaises(ConfigurationError) as ctx:
            self.load(text)
        self.assertIn(fragment, str(ctx.exception))


class ShippedIniTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = load_settings(SHIPPED)

    def sensor(self, section):
        return next(s for s in self.s.sensors if s.section == section)

    def test_never_seeds_demo_history(self):
        self.assertEqual(self.s.demo.seed_history_hours, 0)

    def test_system_and_dashboard(self):
        s = self.s
        self.assertEqual(s.input_mode, "file")
        self.assertEqual(s.application.mode, "development")
        self.assertEqual(s.application.capture_directory, PROJECT_ROOT / "data" / "capture")
        self.assertEqual(s.dashboard.port, 8501)
        self.assertEqual(s.dashboard.bind_address, "127.0.0.1")
        self.assertFalse(s.dashboard.debug)

    def test_met_is_active_file_sensor(self):
        s = self.s
        self.assertEqual(s.sensor.section, "Met_Source")
        self.assertEqual(s.sensor.freshness_threshold_seconds, 5.0)
        self.assertIsNone(s.serial)
        self.assertEqual(s.file.path, PROJECT_ROOT / "data" / "RMYoung_2.txt")
        self.assertEqual(s.file.replay_interval_ms, 5000)
        self.assertTrue(s.file.loop)

    def test_current_and_motion(self):
        cur = self.sensor("Current_Source")
        self.assertTrue(cur.enabled)
        self.assertEqual(cur.source_type, "file")
        self.assertEqual(cur.data_format, "AWAC")
        self.assertEqual(cur.freshness_threshold_seconds, 900.0)
        self.assertEqual(cur.file.path, PROJECT_ROOT / "data" / "AWAC_BELQ_bin_can_run.txt")
        self.assertEqual(cur.file.replay_interval_ms, 1000)
        mot = self.sensor("Motion_Source")
        self.assertEqual(mot.data_format, "TSS1")
        self.assertEqual(mot.file.path, PROJECT_ROOT / "captures" / "sensor_TTS_DMS-25.bin")
        self.assertEqual(mot.file.replay_interval_ms, 1000)

    def test_none_sources_disabled(self):
        for name in ("TideWave_Source", "Nav_Source", "GPS_Source"):
            sensor = self.sensor(name)
            self.assertFalse(sensor.enabled, name)
            self.assertEqual(sensor.source_type, "none")
        self.assertEqual(self.sensor("TideWave_Source").data_format, "MidasDWR")

    def test_adcp_tidewave(self):
        a = self.s.adcp
        self.assertEqual((a.head_depth, a.blanking, a.bin_size, a.number_of_bins, a.update_rate),
                         (6.8, 2.0, 2.0, 30, 600.0))
        t = self.s.tide_wave
        self.assertEqual((t.head_depth, t.water_level_correction, t.update_rate, t.remote_tide_wave_location_id),
                         (4.27, 0.0, 1.0, 3))

    def test_calibration(self):
        c = self.s.met_calibration
        self.assertTrue(c.wind_speed_1.enabled)
        self.assertEqual((c.wind_speed_1.constant, c.wind_speed_1.factor), (0.0, 1.001))
        self.assertEqual((c.wind_direction_1.constant, c.wind_direction_1.factor), (-2.0, 1.003))
        self.assertFalse(c.wind_speed_2.enabled)
        self.assertFalse(c.wind_direction_2.enabled)
        self.assertTrue(c.temperature.enabled)
        self.assertTrue(c.humidity.enabled)
        self.assertEqual((c.pressure.enabled, c.pressure.constant, c.pressure.factor), (True, 10.0, 1.0))
        self.assertEqual(c.pressure_height, 20.0)
        self.assertFalse(c.rainfall.enabled)

    def test_amol_and_no_rtdatalogger(self):
        a = self.s.amol
        self.assertEqual((a.test_mode, a.logging_mode, a.met_ocean_version, a.location_id), (0, 5, "4.0.0.0", 900))
        self.assertTrue(a.web_svc_url.startswith("https://"))
        ini = ConfigParser()
        ini.read(SHIPPED, encoding="utf-8")
        self.assertEqual(a.web_svc_url, ini["AMOL"]["WebSvcURL"].strip())
        self.assertIsNone(self.s.rtdatalogger)

    def test_wind_sensor_defaults(self):
        self.assertEqual(self.s.wind_sensor.wind_direction_reference, "RELATIVE")
        self.assertEqual(self.s.wind_sensor_names.wind_sensor_1_label, "Starboard")
        self.assertEqual(self.s.wind_sensor_names.wind_sensor_2_label, "Port")

    def test_frozen(self):
        with self.assertRaises(Exception):
            self.s.dashboard.port = 1


class LoaderTests(TempIni, unittest.TestCase):
    def test_missing_file(self):
        with self.assertRaises(ConfigurationError) as ctx:
            load_settings(self.tmp / "nope.ini")
        self.assertIn("Configuration file does not exist: ", str(ctx.exception))

    def test_port_source_parsed(self):
        s = self.load(SYSTEM + PORT_SOURCE)
        self.assertIsNone(s.file)
        self.assertEqual((s.serial.port, s.serial.baud_rate, s.serial.parity, s.serial.data_bits, s.serial.stop_bits),
                         ("COM3", 9600, "N", 8, 1.0))
        self.assertEqual((s.serial.timeout_ms, s.serial.flow_control, s.serial.encoding, s.serial.line_terminator),
                         (5000, "none", "ascii", "\r\n"))
        self.assertEqual(s.sensor.freshness_threshold_seconds, 60.0)
        self.assertEqual(s.sensor.name, "Met_Source")

    def test_parity_codes_and_text(self):
        for raw, want in (("1", "O"), ("2", "E"), ("3", "M"), ("4", "S"), ("None", "N"), ("even", "E")):
            s = self.load(SYSTEM + PORT_SOURCE.replace("ComPortParity = 0", f"ComPortParity = {raw}"))
            self.assertEqual(s.serial.parity, want, raw)

    def test_port_verbatim_terminator_and_stopbits(self):
        text = SYSTEM + PORT_SOURCE.replace("ComPortNo = 3", "ComPortNo = /dev/ttyUSB0").replace(
            "ComPortStopBits = 1", "ComPortStopBits = 1.5\nLineTerminator = \\n\nFlowControl = RTSCTS")
        s = self.load(text)
        self.assertEqual(s.serial.port, "/dev/ttyUSB0")
        self.assertEqual(s.serial.stop_bits, 1.5)
        self.assertEqual(s.serial.line_terminator, "\n")
        self.assertEqual(s.serial.flow_control, "rtscts")

    def test_invalid_serial_values(self):
        cases = {
            "ComPortParity = 0": ("ComPortParity = 7", "parity"),
            "ComPortBaud = 9600": ("ComPortBaud = 0", "baud"),
            "ComPortStopBits = 1": ("ComPortStopBits = 3", "stop bits"),
            "ComPortBitLength = 8": ("ComPortBitLength = 9", "data bits"),
        }
        for old, (new, fragment) in cases.items():
            with self.subTest(new):
                self.assertRejected(SYSTEM + PORT_SOURCE.replace(old, new), fragment)
        self.assertRejected(SYSTEM + PORT_SOURCE.replace("ComPortBaud = 9600", "ComPortBaud = fast"),
                            "Invalid configuration value: ")
        self.assertRejected(SYSTEM + PORT_SOURCE + "LineTerminator = \\x\n", "LineTerminator")
        self.assertRejected(SYSTEM + PORT_SOURCE + "FlowControl = dsr\n", "flow")
        self.assertRejected(SYSTEM + PORT_SOURCE.replace("ComPortBitLength = 8\n", ""), "ComPortBitLength")

    def test_invalid_datasource(self):
        self.assertRejected(SYSTEM + PORT_SOURCE.replace("DataSource = PORT", "DataSource = USB"),
                            "DataSource must be 'File', 'Port' or 'NONE'")

    def test_missing_required_system_keys(self):
        for key in ("Mode", "InputMode", "CaptureDirectory", "SharedReportDirectory", "ActiveSensor",
                    "DashboardPort", "DashboardRefreshSeconds", "DashboardDebug",
                    "DevelopmentBindAddress", "TestSiteBindAddress"):
            with self.subTest(key):
                text = "\n".join(l for l in SYSTEM.splitlines() if not l.startswith(key + " ")) + "\n"
                self.assertRejected(text + PORT_SOURCE, key)
        self.assertRejected(PORT_SOURCE, "System")

    def test_mode_input_mode_debug_port(self):
        self.assertRejected(SYSTEM.replace("Mode = development", "Mode = prod") + PORT_SOURCE, "Mode")
        self.assertRejected(SYSTEM.replace("InputMode = File", "InputMode = tcp") + PORT_SOURCE, "InputMode")
        self.assertRejected(SYSTEM.replace("DashboardDebug = 0", "DashboardDebug = maybe") + PORT_SOURCE,
                            "Invalid configuration value: ")
        for port in ("0", "65536"):
            self.assertRejected(SYSTEM.replace("DashboardPort = 8501", f"DashboardPort = {port}") + PORT_SOURCE,
                                "dashboard.port must be between 1 and 65535.")
        self.assertRejected(SYSTEM.replace("DashboardRefreshSeconds = 1", "DashboardRefreshSeconds = 0") + PORT_SOURCE,
                            "DashboardRefreshSeconds")
        s = self.load(SYSTEM.replace("Mode = development", "Mode = TEST_SITE").replace("DashboardDebug = 0", "DashboardDebug = on") + PORT_SOURCE)
        self.assertEqual(s.dashboard.bind_address, "192.168.0.154")
        self.assertTrue(s.dashboard.debug)

    def test_no_sensor_sections(self):
        self.assertRejected(SYSTEM + "[AMOL]\nTestMode=0\nLoggingMode=0\nMetOceanVersion=4.0.0.0\nLocationID=1\n",
                            "sensor")

    def test_reserved_sections_not_sensors(self):
        s = self.load(SYSTEM + PORT_SOURCE + "[HeaveDisplay]\nHeaveAtSensorEnabled = 1\nDataSource = FILE\n")
        self.assertEqual([x.section for x in s.sensors], ["Met_Source"])
        self.assertTrue(s.heave_display.heave_at_sensor_enabled)

    def test_current_slice_seconds(self):
        self.assertEqual(self.load(SYSTEM + PORT_SOURCE).operational_display.current_slice_seconds, 10.0)
        s = self.load(SYSTEM + PORT_SOURCE + "[Operational_Display]\nCurrentSliceSeconds = 2.5\n")
        self.assertEqual(s.operational_display.current_slice_seconds, 2.5)
        self.assertEqual([x.section for x in s.sensors], ["Met_Source"])
        for bad in ("0", "-3", "abc", "inf"):
            self.assertRejected(SYSTEM + PORT_SOURCE + f"[Operational_Display]\nCurrentSliceSeconds = {bad}\n",
                                "CurrentSliceSeconds")

    def test_demo_seed_hours(self):
        self.assertEqual(self.load(SYSTEM + PORT_SOURCE).demo.seed_history_hours, 0)
        self.assertEqual(self.load(SYSTEM + PORT_SOURCE + "[Demo]\nSeedHistoryHours = 24\n").demo.seed_history_hours, 24)
        self.assertEqual(self.load(SYSTEM + PORT_SOURCE + "[Demo]\nSeedHistoryHours = 0\n").demo.seed_history_hours, 0)
        for bad in ("25", "-1", "1.5", "abc"):
            self.assertRejected(SYSTEM + PORT_SOURCE + f"[Demo]\nSeedHistoryHours = {bad}\n", "SeedHistoryHours")

    def test_active_sensor_must_exist_and_be_enabled(self):
        self.assertRejected(SYSTEM.replace("ActiveSensor = Met_Source", "ActiveSensor = Nope") + PORT_SOURCE,
                            "ActiveSensor")
        self.assertRejected(SYSTEM + PORT_SOURCE.replace("DataSource = PORT", "DataSource = NONE"), "ActiveSensor")
        s = self.load(SYSTEM.replace("ActiveSensor = Met_Source", "ActiveSensor = met_source") + PORT_SOURCE)
        self.assertEqual(s.sensor.section, "Met_Source")

    def test_source_type_fallback_to_input_mode(self):
        data = self.tmp / "met.txt"
        data.write_text("x\n")
        s = self.load(SYSTEM + f"[Met_Source]\nEnabled = yes\nName = Met\nFreshnessThresholdSeconds = 7\n"
                               f"LogRaw = 1\nFilePath = {data}\nReplayIntervalMs = 250\nLoop = off\n")
        self.assertEqual(s.sensors[0].source_type, "file")
        self.assertTrue(s.sensors[0].log_raw)
        self.assertEqual((s.sensor.name, s.sensor.freshness_threshold_seconds), ("Met", 7.0))
        self.assertEqual((s.file.path, s.file.replay_interval_ms, s.file.loop), (data, 250, False))
        self.assertRejected(SYSTEM + f"[Met_Source]\nEnabled = 1\nName = Met\nFreshnessThresholdSeconds = 7\n"
                                     f"FilePath = {data}\n", "ReplayIntervalMs")

    def test_legacy_file_defaults(self):
        data = self.tmp / "met.txt"
        data.write_text("x\n")
        s = self.load(SYSTEM + f"[Met_Source]\nDataSource = File\nFilePath = {data}\n")
        self.assertEqual((s.file.replay_interval_ms, s.file.loop), (6000, True))

    def test_file_must_exist_and_delay_positive(self):
        self.assertRejected(SYSTEM + "[Met_Source]\nDataSource = FILE\nFilePath = data\\missing_zz.txt\n",
                            "File.FilePath does not exist")
        data = self.tmp / "met.txt"
        data.write_text("x\n")
        self.assertRejected(SYSTEM + f"[Met_Source]\nDataSource = FILE\nFilePath = {data}\nFileReadDelay = 0\n",
                            "FileReadDelay")

    def test_dataformat_fallback_and_tidewave_validation(self):
        s = self.load(SYSTEM + PORT_SOURCE + "[DWR]\nDataSource = NONE\n[Tide]\nDataSource = NONE\n")
        by = {x.section: x for x in s.sensors}
        self.assertEqual(by["DWR"].data_format, "MidasDWR")
        self.assertEqual(by["Tide"].data_format, "730D")
        self.assertRejected(SYSTEM + PORT_SOURCE + "[TideWave_Source]\nDataSource = NONE\nDataFormat = XYZ\n",
                            "DataFormat")

    def test_optional_sections_defaults(self):
        s = self.load(SYSTEM + PORT_SOURCE)
        self.assertIsNone(s.amol)
        self.assertIsNone(s.rtdatalogger)
        self.assertIsNone(s.met_email_warnings)
        c = s.met_calibration
        for ch in (c.wind_speed_1, c.wind_direction_1, c.wind_speed_2, c.wind_direction_2,
                   c.temperature, c.humidity, c.pressure, c.rainfall):
            self.assertFalse(ch.enabled)
        self.assertEqual(c.pressure_height, 0.0)
        self.assertEqual(s.wind_sensor.windtracker_port_number, 14)
        self.assertEqual(s.wind_sensor.location_image_type, 4)
        self.assertEqual(s.adcp.number_of_bins, 0)
        self.assertEqual(s.manual_heading.manual_heading, 0.0)
        self.assertFalse(s.heave_display.heave_at_sensor_enabled)

    def test_met_calibration_partial_rejected(self):
        self.assertRejected(SYSTEM + PORT_SOURCE + "[Met_Calibration]\nPressureHeight = 20\n", "Met_Calibration")

    def test_amol_required_keys(self):
        self.assertRejected(SYSTEM + PORT_SOURCE + "[AMOL]\nTestMode = 0\n", "LoggingMode")

    def test_rtdatalogger_section(self):
        s = self.load(SYSTEM + PORT_SOURCE + "[RTDataLogger]\nEnabled = 1\nDllFolder = RTDataLogger\n")
        self.assertTrue(s.rtdatalogger.enabled)
        self.assertEqual(s.rtdatalogger.dll_folder, PROJECT_ROOT / "RTDataLogger")
        self.assertEqual(s.rtdatalogger.logging_dir, PROJECT_ROOT / "RTDataLogger_LogFiles")
        self.assertRejected(SYSTEM + PORT_SOURCE + "[RTDataLogger]\nEnabled = 1\n", "DllFolder")
        s = self.load(SYSTEM + PORT_SOURCE + "[RTDataLogger]\nEnabled = 0\n")
        self.assertFalse(s.rtdatalogger.enabled)

    def test_new_style_requires_name_and_freshness(self):
        self.assertRejected(SYSTEM + "[Met_Source]\nEnabled = 1\nSourceType = Port\n", "Name")

    def test_freshness_positive(self):
        self.assertRejected(SYSTEM + PORT_SOURCE + "FreshnessThresholdSeconds = 0\n", "FreshnessThresholdSeconds")

    def test_inline_comment_not_stripped(self):
        self.assertRejected(SYSTEM + PORT_SOURCE.replace("ComPortBaud = 9600", "ComPortBaud = 9600 ; baud"),
                            "Invalid configuration value: ")

    def test_sensor_config_defaults(self):
        sc = SensorConfig(section="Motion_Source", source_type="file", data_format="TSS1")
        self.assertTrue(sc.enabled)
        self.assertIsNone(sc.file)
        self.assertEqual(sc.freshness_threshold_seconds, 60.0)


if __name__ == "__main__":
    unittest.main()
