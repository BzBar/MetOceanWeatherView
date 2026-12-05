"""RM Young calibration, gusts and pressure correction goldens (SPEC 4.1.3)."""
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from config import CalibrationChannel, MetCalibrationConfig, WindSensorConfig, load_settings
from gust_processor import GustProcessor
from pressure_correction import correct_pressure
from rm_young_calibration import RMYoungCalibrationEngine
from rm_young_parser import RMYoungParser

ROOT = Path(__file__).resolve().parents[1]
REC1 = "20-06-12 09:22:34 008.8 255.8 007.7 006.0 236.0 005.8 029.5 067.0 1006.0 000.0"
REC2 = "20-06-12 09:22:35 009.0 252.2 008.0 006.0 237.9 005.9 029.5 067.0 1006.0 000.0"
T0 = datetime(2020, 6, 12, 9, 22, 34)


def shipped():
    return load_settings(ROOT / "config" / "metrtgen2.ini").met_calibration


class GoldenCalibrationTests(unittest.TestCase):
    def test_shipped_ini_matches_spec_calibration(self):
        cal = shipped()
        self.assertEqual(cal.wind_speed_1, CalibrationChannel(True, 0.0, 1.001))
        self.assertEqual(cal.wind_direction_1, CalibrationChannel(True, -2.0, 1.003))
        self.assertEqual(cal.pressure, CalibrationChannel(True, 10.0, 1.0))
        self.assertFalse(cal.wind_speed_2.enabled or cal.wind_direction_2.enabled or cal.rainfall.enabled)
        self.assertEqual(cal.pressure_height, 20.0)

    def test_two_golden_records(self):
        engine, parser, cal = RMYoungCalibrationEngine(), RMYoungParser(), shipped()
        out1 = engine.calibrate(parser.parse(REC1, 1), cal, WindSensorConfig())
        out2 = engine.calibrate(parser.parse(REC2, 2), cal, WindSensorConfig())
        expected1 = dict(wind_speed_1=8.8088, wind_direction_1=254.5614, wind_gust_1=7.7, wind_speed_2=0.0,
                         wind_direction_2=0.0, wind_gust_2=5.8, temperature=29.5, humidity=67.0,
                         pressure=1018.5235470726898, rainfall=0.0)
        expected2 = dict(expected1, wind_speed_1=9.009, wind_direction_1=250.9506, wind_gust_1=8.0, wind_gust_2=5.9)
        for out, expected in ((out1, expected1), (out2, expected2)):
            for name, value in expected.items():
                self.assertAlmostEqual(getattr(out, name), value, delta=1e-9, msg=name)
        self.assertEqual((out1.version, out1.raw_message, out1.observed_at), (1, REC1, T0))

    def test_test_config_speed_and_direction_with_heading(self):
        cal = MetCalibrationConfig(wind_speed_1=CalibrationChannel(True, 1.0, 2.0),
                                   wind_direction_1=CalibrationChannel(True, -2.0, 1.0))
        raw = RMYoungParser().parse(REC1.replace("008.8 255.8", "3.0 -350"), 1)
        out = RMYoungCalibrationEngine().calibrate(raw, cal, WindSensorConfig(), external_heading=20.0)
        self.assertAlmostEqual(out.wind_speed_1, 8.0, delta=1e-9)
        self.assertAlmostEqual(out.wind_direction_1, 28.0, delta=1e-9)

    def test_missing_pressure_with_enabled_channel_is_none(self):
        raw = RMYoungParser().parse(REC1.replace("1006.0", "******"), 1)
        self.assertIsNone(RMYoungCalibrationEngine().calibrate(raw, shipped(), WindSensorConfig()).pressure)

    def test_disabled_channels_are_zero_and_gusts_not_scaled(self):
        raw = RMYoungParser().parse(REC1, 1)
        out = RMYoungCalibrationEngine().calibrate(raw, MetCalibrationConfig(), WindSensorConfig())
        self.assertEqual((out.wind_speed_1, out.wind_direction_1, out.temperature, out.pressure), (0.0, 0.0, 0.0, 0.0))
        self.assertEqual((out.wind_gust_1, out.wind_gust_2), (7.7, 5.8))


class PressureCorrectionTests(unittest.TestCase):
    def test_goldens(self):
        self.assertAlmostEqual(correct_pressure(1000, True, 0), 999.6900, delta=1e-3)
        self.assertAlmostEqual(correct_pressure(1000, True, 35), 1003.952, delta=1e-3)

    @unittest.expectedFailure
    def test_spec_1006_golden(self):
        # SPEC 4.1.3 says 1006 -> 1002.1238 (const 0, h 20); the formula gives 1008.273.
        # 1002.1238 is what (1000, h 20) yields: suspected transcription error, reported to owner.
        self.assertAlmostEqual(correct_pressure(1006, True, 20), 1002.1238, delta=1e-3)

    def test_edge_cases(self):
        self.assertEqual(correct_pressure(1006.0, False, 20), 1006.0)
        self.assertEqual(correct_pressure(0.0, False, 20), 0.0)
        self.assertIsNone(correct_pressure(None, True, 20))
        self.assertIsNone(correct_pressure(0.0, True, 20))
        self.assertIsNone(correct_pressure(-5.0, True, 20))
        self.assertIsNone(correct_pressure(1000.0, True, -50000.0))  # base <= 0


class GustProcessorTests(unittest.TestCase):
    def test_two_minute_window_on_record_clock_per_sensor(self):
        g = GustProcessor()
        self.assertEqual(g.process(T0, 9.0, None), (9.0, None))
        self.assertEqual(g.process(T0 + timedelta(seconds=60), 5.0, 2.0), (9.0, 2.0))
        self.assertEqual(g.process(T0 + timedelta(seconds=120), None, None), (9.0, 2.0))
        self.assertEqual(g.process(T0 + timedelta(seconds=121), 4.0, None), (5.0, 2.0))
        self.assertEqual(g.process(T0 + timedelta(seconds=300), None, None), (None, None))


if __name__ == "__main__":
    unittest.main()
