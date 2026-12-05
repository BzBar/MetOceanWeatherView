"""RTDataLogger payload formatters (SPEC 8.3.1-8.3.5, 4.4.5): exact golden strings."""
import math
import unittest
from datetime import datetime
from pathlib import Path

from adcp_fixtures import GOLDEN_FRAME
from config import CalibrationChannel, MetCalibrationConfig
from current_adcp import CurrentBin, CurrentProfileRecord, DataFormat, awac_layout, derive_setup, parse_awac
from meteorological_summary import MeteorologicalSummary
from motion import MotionMinuteSummary
from rtdatalogger_current_payload import format_current_datagram
from rtdatalogger_met_payload import format_met_datagram
from rtdatalogger_motion_payload import format_motion_datagram
from rtdatalogger_version import require_version
from rtdatalogger_wavetide_payload import format_tide_datagram, format_wave_datagram
from wave_tide import MidasDWRParser, WaveTideField, WaveTideRecord

V4 = "4.0.0.0"
ON, OFF = CalibrationChannel(enabled=True), CalibrationChannel(enabled=False)
SVF = Path(__file__).resolve().parents[1] / "data" / "MidasDWR_261102102133_SVF.txt"
AT = datetime(2026, 11, 2, 10, 22)


def met_summary(**kw):
    values = dict(record_time=datetime(2026, 11, 5, 9, 36, 48), no_of_wind=60, no_of_misc=60,
                  ws1_average=5.8, wd1_mean=264.9, wg1_max=8.7, ws2_average=6.2, wd2_mean=235.8,
                  wg2_max=6.7, temperature_average=29.5, pressure_average=None,
                  humidity_average=67.0, rainfall=0.0)
    values.update(kw)
    return MeteorologicalSummary(**values)


def met_calibration(**kw):
    channels = dict(wind_speed_1=ON, wind_direction_1=ON, wind_speed_2=ON, wind_direction_2=ON,
                    temperature=ON, humidity=OFF, pressure=ON, rainfall=OFF)
    channels.update(kw)
    return MetCalibrationConfig(**channels)


class VersionTests(unittest.TestCase):
    def test_accepts_4_and_above(self):
        for v in ("4.0.0.0", "4.0.0.1", "10.0.0.0", " 4.1.0.0 "):
            require_version(v)

    def test_refuses_older_or_malformed(self):
        for v in ("3.9.9.9", "3.10.0.0", "4.0.0", "4.0.0.0.0", "a.b.c.d", "", None):
            with self.subTest(v=v), self.assertRaises(ValueError):
                require_version(v)


class MetPayloadTests(unittest.TestCase):
    def test_matches_the_real_legacy_line(self):
        self.assertEqual(format_met_datagram(met_summary(), met_calibration(), V4, False),
                         "2026-11-05 09:36:48,29.5,NULL,NULL,NULL,5.8,264.9,8.7,6.2,235.8,6.7")

    def test_pressure_needs_enabled_and_raw_seen(self):
        s = met_summary(pressure_average=1018.5235470726898)
        self.assertEqual(format_met_datagram(s, met_calibration(), V4, True).split(",")[2], "1018.5")
        self.assertEqual(format_met_datagram(s, met_calibration(), V4, False).split(",")[2], "NULL")
        self.assertEqual(format_met_datagram(s, met_calibration(pressure=OFF), V4, True).split(",")[2], "NULL")

    def test_enabled_flags_gust_follows_speed(self):
        cal = met_calibration(wind_speed_1=OFF, wind_direction_2=OFF, humidity=ON, rainfall=ON)
        self.assertEqual(format_met_datagram(met_summary(), cal, V4, False),
                         "2026-11-05 09:36:48,29.5,NULL,67.0,0.0,NULL,264.9,NULL,6.2,NULL,6.7")
        cal = met_calibration(wind_speed_2=OFF, temperature=OFF)
        self.assertEqual(format_met_datagram(met_summary(), cal, V4, False),
                         "2026-11-05 09:36:48,NULL,NULL,NULL,NULL,5.8,264.9,8.7,NULL,235.8,NULL")

    def test_none_and_non_finite_are_null_negative_kept(self):
        s = met_summary(temperature_average=-1.25, ws1_average=None, wd1_mean=math.nan, wg1_max=math.inf)
        self.assertEqual(format_met_datagram(s, met_calibration(), V4, False),
                         "2026-11-05 09:36:48,-1.2,NULL,NULL,NULL,NULL,NULL,NULL,6.2,235.8,6.7")

    def test_version_refused(self):
        with self.assertRaises(ValueError):
            format_met_datagram(met_summary(), met_calibration(), "3.0.0.0", False)


class CurrentPayloadTests(unittest.TestCase):
    STAMP = datetime(2026, 11, 3, 14, 14, 52)

    def profile(self, *bins):
        return CurrentProfileRecord(DataFormat.AWAC, None, None, tuple(bins))

    def test_single_bin_golden(self):
        rec = self.profile(CurrentBin(10.8, 0.094, 264.6, 0, 30.17))
        self.assertEqual(format_current_datagram(rec, self.STAMP, V4),
                         "2026-11-03 14:14:52,10.80,31,30.17,0.09,265;")

    def test_real_frame_30_rows(self):
        rec = parse_awac(GOLDEN_FRAME, derive_setup(6.8, 2.0, 2.0, 30), awac_layout(30))
        out = format_current_datagram(rec, datetime(2026, 11, 3, 21, 3, 24), V4)
        self.assertTrue(out.startswith(
            "2026-11-03 21:03:24,10.80,31,30.20,0.41,126;2026-11-03 21:03:24,12.80,31,NULL,0.27,131;"
            "2026-11-03 21:03:24,14.80,31,NULL,0.32,143;"))
        self.assertTrue(out.endswith(";"))
        rows = out[:-1].split(";")
        self.assertEqual(len(rows), 30)
        for i, row in enumerate(rows):
            fields = row.split(",")
            self.assertEqual(len(fields), 6)
            self.assertEqual(fields[0], "2026-11-03 21:03:24")
            self.assertEqual(fields[2], "31")
            self.assertEqual(fields[3] != "NULL", i == 0)

    def test_null_rule_and_sensor_types(self):
        rec = self.profile(CurrentBin(-1.0, math.nan, None, 1, -0.5), CurrentBin(2.0, 0.0, 0.0, 2, None))
        self.assertEqual(format_current_datagram(rec, self.STAMP, V4),
                         "2026-11-03 14:14:52,NULL,32,NULL,NULL,NULL;"
                         "2026-11-03 14:14:52,2.00,33,NULL,0.00,0;")

    def test_empty_profile_and_version_refused(self):
        with self.assertRaises(ValueError):
            format_current_datagram(self.profile(), self.STAMP, V4)
        with self.assertRaises(ValueError):
            format_current_datagram(self.profile(CurrentBin(1.0, 1.0, 1.0)), self.STAMP, "3.9.9.9")


def svf_records(baro, wlc):
    parser = MidasDWRParser(water_level_correction=wlc, baro_pressure_dbar=lambda: baro)
    with open(SVF, newline="") as f:
        tide_a, block_a = [r for r in (parser.parse_line(line, AT) for line in f) if r is not None][:2]
    return tide_a, block_a


def record(kind, **values):
    return WaveTideRecord(kind, "MidasDWR", AT, tuple(WaveTideField(k, v, None) for k, v in values.items()))


class WavePayloadTests(unittest.TestCase):
    def test_block_a_goldens(self):
        _, block_a = svf_records(10.1, 0.25)
        self.assertEqual(format_wave_datagram(block_a, AT, 5.0, V4),
                         "2026-11-02 10:22:00,5.00,7.046336,0.559877,0.976043,0.466275,0.373821,4.086143,"
                         "4.011902,4.063492,4.266667,199.161179,0.203125,293,244")
        _, block_a = svf_records(0, 0)
        self.assertEqual(format_wave_datagram(block_a, AT, 4.27, V4),
                         "2026-11-02 10:22:00,4.27,16.851090,0.559877,0.976043,0.466275,0.373821,4.086143,"
                         "4.011902,4.063492,4.266667,199.161179,0.203125,293,244")

    def test_legacy_db_row_round_trip(self):
        rec = record("wave", WaterLevel=5.577543, SigWaveHeight=0.954786, MaxWaveHeight=1.645076,
                     ETAMin=0.935685, ETAMax=0.679425, MeanWavePeriod=4.673647, ZeroUpPeriod=4.515941,
                     SpecPeakPeriod=4.923077, SigPeriod=5.169231, Energy=579.205203,
                     PeakFrequency=0.1875, PeakDirection=62, MeanDirection=64)
        self.assertEqual(format_wave_datagram(rec, datetime(2026, 12, 3, 14, 28, 47), 4.88, V4),
                         "2026-12-03 14:28:47,4.88,5.577543,0.954786,1.645076,0.935685,0.679425,4.673647,"
                         "4.515941,4.923077,5.169231,579.205203,0.187500,62,64")

    def test_null_rule(self):
        rec = record("wave", WaterLevel=-0.1, SigWaveHeight=math.nan, PeakDirection=-1.0, MeanDirection=359.6)
        self.assertEqual(format_wave_datagram(rec, AT, -1.0, V4),
                         "2026-11-02 10:22:00,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,360")

    def test_wrong_kind_and_version_refused(self):
        tide_a, block_a = svf_records(0, 0)
        with self.assertRaises(ValueError):
            format_wave_datagram(tide_a, AT, 4.27, V4)
        with self.assertRaises(ValueError):
            format_wave_datagram(block_a, AT, 4.27, "3.0.0.0")


class TidePayloadTests(unittest.TestCase):
    def test_tide_a_goldens(self):
        tide_a, _ = svf_records(10.1, 0.25)
        self.assertEqual(format_tide_datagram(tide_a, AT, 5.0, V4),
                         "2026-11-02 10:22:00,5.00,7.016551,0.030861,29.756000,0.006000,NULL,NULL,NULL,NULL")
        tide_a, _ = svf_records(0, 0)
        self.assertEqual(format_tide_datagram(tide_a, AT, 4.27, V4),
                         "2026-11-02 10:22:00,4.27,16.821304,0.030861,29.756000,0.006000,NULL,NULL,NULL,NULL")

    def test_legacy_db_row_round_trip(self):
        rec = record("tide", Depth=6.119109, DepthSD=0.048780, TemperatureSD=0.657)
        self.assertEqual(format_tide_datagram(rec, datetime(2026, 12, 3, 14, 29, 5), 4.86, V4),
                         "2026-12-03 14:29:05,4.86,6.119109,0.048780,NULL,0.657000,NULL,NULL,NULL,NULL")

    def test_depth_keeps_negative_others_null(self):
        rec = record("tide", Depth=-0.5, DepthSD=-0.1, Temperature=math.nan, Conductivity=-1.0)
        self.assertEqual(format_tide_datagram(rec, AT, -2.0, V4),
                         "2026-11-02 10:22:00,NULL,-0.500000,NULL,NULL,NULL,NULL,NULL,NULL,NULL")

    def test_wrong_kind_and_version_refused(self):
        tide_a, block_a = svf_records(0, 0)
        with self.assertRaises(ValueError):
            format_tide_datagram(block_a, AT, 4.27, V4)
        with self.assertRaises(ValueError):
            format_tide_datagram(tide_a, AT, 4.27, "3.0.0.0")


class MotionPayloadTests(unittest.TestCase):
    T = datetime(2026, 1, 1, 0, 1)

    def test_golden(self):
        s = MotionMinuteSummary(self.T, 1, 1, 0.0, 0.0, 0.0, -0.41, -0.41, -0.41, 1.41, 1.41, 1.41)
        self.assertEqual(format_motion_datagram(s),
                         "2026-01-01 00:01:00,0.00,0.00,0.00,-0.4,-0.4,-0.4,1.4,1.4,1.4")

    def test_empty_window_all_null(self):
        s = MotionMinuteSummary(self.T, 0, 0, None, None, None, None, None, None, None, None, None)
        self.assertEqual(format_motion_datagram(s), "2026-01-01 00:01:00" + ",NULL" * 9)

    def test_no_heave_only_heave_null(self):
        s = MotionMinuteSummary(self.T, 2, 0, None, None, None, -0.41, -0.5, -0.3, 1.41, 1.3, 1.5)
        self.assertEqual(format_motion_datagram(s),
                         "2026-01-01 00:01:00,NULL,NULL,NULL,-0.4,-0.5,-0.3,1.4,1.3,1.5")


if __name__ == "__main__":
    unittest.main()
