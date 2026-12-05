"""MidasDWR wave/tide parsing and processing goldens (SPEC 4.3, 6.B 4.1-4.3).

Synthetic inputs in data/MidasDWR_261102102133_SVF.txt are the 6-dp inversions of the
4.3.4 goldens (e.g. th = 16.851090094574413/K = 16.926920); all goldens hit 1e-9.
"""
import math
import unittest
from datetime import datetime, timezone
from pathlib import Path

from wave_tide import (CURRENT_PARAMETER_DEFINITIONS, K, TIDE_PARAMETER_DEFINITIONS,
                       WAVE_PARAMETER_DEFINITIONS, MidasDWRParser, Parse730DParser,
                       WaveTideField, WaveTideRecord, derive_current_vector, display_unit,
                       verify_wave)

ROOT = Path(__file__).resolve().parents[1]
SVF = ROOT / "data" / "MidasDWR_261102102133_SVF.txt"
AT = datetime(2026, 11, 2, 10, 22, tzinfo=timezone.utc)
HDR = "th\thts\tHs\tETAMAX\tETAMIN\tT1\tTz\tTp\tT1/3\tHmax\tE"
UNITS = "dBar abs\tdBar\tdBar\tdBar\tdBar\tSecs\tSecs\tSecs\tSecs\tdBar\tdBar^2.secs"
VALUES = "15.261394\t-0.000006\t0.294395\t0.252048\t-0.289718\t3.257405\t3.181594\t3.011765\t3.162353\t0.462200\t54.573203"


def replay(path, parser=None):
    parser = parser or MidasDWRParser()
    with open(path, newline="") as f:
        return [r for r in (parser.parse_line(line, AT) for line in f) if r is not None]


def feed(parser, *lines):
    return [r for r in (parser.parse_line(line, AT) for line in lines) if r is not None]


class GoldenTests(unittest.TestCase):
    def assertFields(self, record, expected):
        for name, value in expected.items():
            self.assertAlmostEqual(record.value(name), value, delta=1e-9, msg=name)

    def test_k(self):
        self.assertEqual(K, 10000 / (1025 * 9.8))

    def test_svf_replay_order_and_block_a_tide_a_goldens(self):
        records = replay(SVF)
        self.assertEqual([(r.kind, r.source_format) for r in records],
                         [("tide", "MidasDWR"), ("wave", "MidasDWR")] * 2)
        tide_a, block_a = records[0], records[1]
        self.assertFields(block_a, dict(
            WaterLevel=16.851090094574413, SigWaveHeight=0.5598765555002488, ETAMax=0.373820806371329,
            ETAMin=0.46627476356396214, MeanWavePeriod=4.086143, ZeroUpPeriod=4.011902,
            SpecPeakPeriod=4.063492, SigPeriod=4.266667, Energy=199.161179, PeakDirection=292.6,
            PeakFrequency=0.203125, MeanDirection=243.889623, MaxWaveHeight=0.976042996509246,
            TidalSlope=-6.968641e-06))
        self.assertFields(tide_a, dict(
            Depth=16.82130413140866, DepthSD=0.030861124937777999, Temperature=29.756,
            TemperatureSD=0.006, SensorHeading=110.2, VelocityEast=0.006, VelocityNorth=0.009))
        self.assertIsNone(tide_a.value("Conductivity"))
        self.assertIsNone(tide_a.value("Turbidity"))
        vec = derive_current_vector(tide_a)
        self.assertAlmostEqual(vec["speed"], 0.0210258919671706, delta=1e-9)
        self.assertAlmostEqual(vec["direction"], 166.50993247402022, delta=1e-9)
        self.assertIsNone(derive_current_vector(block_a))

    def test_block_b_tide_b(self):
        tide_b, block_b = replay(SVF)[2:]
        self.assertAlmostEqual(block_b.value("th"), 16.885956, delta=1e-12)
        self.assertFields(block_b, dict(PeakDirection=129.2, PeakFrequency=0.226563, MeanDirection=192.700366))
        self.assertAlmostEqual(tide_b.value("Depth"), 16.851 * K, delta=1e-9)
        self.assertAlmostEqual(derive_current_vector(tide_b)["speed"], 1.9438444 * math.hypot(0.034, 0.036), delta=1e-12)

    def test_baro_and_water_level_correction(self):
        """Cross-checked against 8.3.3/8.3.4 payload goldens 7.046336 / 7.016551 at 6 dp."""
        tide_a, block_a = replay(SVF, MidasDWRParser(water_level_correction=0.25, baro_pressure_dbar=lambda: 10.1))[:2]
        self.assertAlmostEqual(block_a.value("WaterLevel"), (16.926920 - 10.1) * K + 0.25, delta=1e-9)
        self.assertAlmostEqual(tide_a.value("Depth"), (16.897 - 10.1) * K + 0.25, delta=1e-9)
        self.assertEqual("%.6f" % block_a.value("WaterLevel"), "7.046336")
        self.assertEqual("%.6f" % tide_a.value("Depth"), "7.016551")
        self.assertEqual("%.6f" % block_a.value("SigWaveHeight"), "0.559877")  # baro only shifts th/p

    def test_max_wave_height_formula_and_zero_t1(self):
        r = feed(MidasDWRParser(), HDR, UNITS, VALUES, ">")[0]
        hs, t1 = 0.294395 * K, 3.257405
        self.assertAlmostEqual(r.value("MaxWaveHeight"), hs * (0.082 + math.sqrt(0.5 * math.log(1020 / t1))), delta=1e-12)
        zero = VALUES.replace("3.257405", "0")
        self.assertEqual(feed(MidasDWRParser(), HDR, UNITS, zero, ">")[0].value("MaxWaveHeight"), 0)

    def test_fields_processed_first_then_raw_and_hmax_column_ignored(self):
        r = feed(MidasDWRParser(), HDR, UNITS, VALUES, ">")[0]
        names = [f.name for f in r.fields]
        self.assertEqual(names[-11:], HDR.split("\t"))
        self.assertEqual(names.index("WaterLevel"), 0)
        self.assertNotIn("Hmax", names[:-11])
        self.assertAlmostEqual(r.value("hmax"), 0.4622, delta=1e-12)  # raw Hmax still reachable
        self.assertEqual(r.value("waterlevel"), r.fields[0].value)  # case-insensitive lookup
        self.assertAlmostEqual(r.value("hs"), 0.294395, delta=1e-12)  # raw tag, no processed twin
        self.assertEqual(r.fields[-11], WaveTideField("th", 15.261394, "dBar abs"))


class StateMachineTests(unittest.TestCase):
    def test_excerpt_file(self):
        records = replay(ROOT / "data" / "MidasDWR.txt")
        self.assertEqual([r.kind for r in records], ["tide", "wave"])
        self.assertAlmostEqual(records[0].value("p"), 15.267, delta=1e-12)

    def test_empty_line_and_bare_prompt(self):
        p = MidasDWRParser()
        self.assertIsNone(p.parse_line("\r\n", AT))
        self.assertIsNone(p.parse_line(">", AT))

    def test_tide_tokens_skipped_and_no_valid_token(self):
        p = MidasDWRParser()
        self.assertIsNone(p.parse_line("T\tjunk\tp=nan\tpd=x", AT))
        r = p.parse_line("T\tjunk\tp=nan\tT=29.7", AT)
        self.assertEqual([f.name for f in r.fields if f.name in ("p", "T")], ["T"])
        self.assertIsNone(r.value("Depth"))
        self.assertEqual(r.received_at, AT)

    def test_tide_does_not_disturb_pending_wave(self):
        out = feed(MidasDWRParser(), HDR, UNITS, VALUES, "T\tp=15.0", ">")
        self.assertEqual([r.kind for r in out], ["tide", "wave"])

    def test_wave_emitted_only_at_prompt(self):
        p = MidasDWRParser()
        self.assertEqual(feed(p, HDR, UNITS, VALUES, "Mean direction = 1.5"), [])
        self.assertEqual(feed(p, ">")[0].value("MeanDirection"), 1.5)
        self.assertEqual(feed(p, ">"), [])  # pending cleared

    def test_wrong_units_count_drops_header(self):
        self.assertEqual(feed(MidasDWRParser(), HDR, "dBar\tdBar", VALUES, ">"), [])

    def test_new_header_clears_pending(self):
        self.assertEqual(feed(MidasDWRParser(), HDR, UNITS, VALUES, HDR, ">"), [])

    def test_non_finite_or_wrong_count_values_ignored(self):
        self.assertEqual(feed(MidasDWRParser(), HDR, UNITS, VALUES.replace("54.573203", "nan"), ">"), [])
        self.assertEqual(feed(MidasDWRParser(), HDR, UNITS, "1.0\t2.0", ">"), [])

    def test_peak_lines_need_pending_and_standalone_frequency_ignored(self):
        p = MidasDWRParser()
        feed(p, "Peak Direction = 10 Deg")
        r = feed(p, HDR, UNITS, VALUES, "Peak Frequency = 0.2 Hz", ">")[0]
        self.assertIsNone(r.value("PeakFrequency"))
        self.assertIsNone(r.value("PeakDirection"))
        r = feed(p, HDR, UNITS, VALUES, "Peak Direction = 10 Deg\tPeak Frequency = 0.2 Hz", ">")[0]
        self.assertEqual(r.value("Peak Frequency"), 0.2)
        self.assertEqual(r.fields[-1], WaveTideField("Peak Frequency", 0.2, "Hz"))

    def test_units_whitespace_collapsed(self):
        r = feed(MidasDWRParser(), HDR, UNITS.replace("dBar abs", "dBar   abs"), VALUES, ">")[0]
        self.assertEqual(display_unit(r, "th"), "dbar absolute")


class VerifyWaveTests(unittest.TestCase):
    def wave(self, **values):
        return WaveTideRecord("wave", "MidasDWR", AT, tuple(WaveTideField(n, v, None) for n, v in values.items()))

    BASE = dict(SigWaveHeight=1.0, MaxWaveHeight=1.8, ETAMin=0.5, ETAMax=0.6,
                MeanWavePeriod=4.0, ZeroUpPeriod=4.0, SpecPeakPeriod=5.0)

    def test_rules(self):
        self.assertTrue(verify_wave(replay(SVF)[1]))
        self.assertTrue(verify_wave(self.wave(**self.BASE)))
        missing = dict(self.BASE)
        del missing["SpecPeakPeriod"]
        self.assertFalse(verify_wave(self.wave(**missing)))
        self.assertFalse(verify_wave(self.wave(**dict(self.BASE, ETAMin=math.nan))))
        self.assertFalse(verify_wave(self.wave(**{k: 0.0 for k in self.BASE})))
        self.assertFalse(verify_wave(self.wave(**dict(self.BASE, MeanWavePeriod=100.0))))


class DisplayUnitTests(unittest.TestCase):
    def test_midas_units(self):
        r = replay(SVF)[1]
        expected = {"th": "dbar absolute", "Hs": "dbar", "T1": "sec", "E": "dbar² sec", "Peak Direction": "degree",
                    "Peak Frequency": "Hz", "WaterLevel": "m", "MeanWavePeriod": "sec", "PeakDirection": "degree",
                    "Energy": "dbar² sec", "missing": None}
        self.assertEqual({n: display_unit(r, n) for n in expected}, expected)
        rec = WaveTideRecord("wave", "MidasDWR", AT, (WaveTideField("a", 1.0, "seconds"), WaveTideField("b", 1.0, "degrees"),
                                                       WaveTideField("c", 1.0, None)))
        self.assertEqual([display_unit(rec, n) for n in "abc"], ["sec", "degree", None])
        tide = replay(SVF)[0]
        self.assertEqual([display_unit(tide, n) for n in ("Depth", "Temperature", "VelocityEast", "SensorHeading", "p")],
                         ["m", "°C", "m/s", "degree", None])

    def test_730d_units_by_name(self):
        rec = WaveTideRecord("wave", "730D", AT, tuple(WaveTideField(n, 1.0, None) for n in
                             ("WaterLevel", "th", "Tz", "D", "U", "Td", "Cd", "Other")))
        self.assertEqual([display_unit(rec, f.name) for f in rec.fields],
                         ["m", "dBar", "sec", "degree", "m/s", "°C", "mS/cm", None])


class ParameterDefinitionTests(unittest.TestCase):
    def defs(self, d):
        return [(x["label"], tuple(x["aliases"])) for x in d]

    def test_exact_order(self):
        self.assertEqual(self.defs(WAVE_PARAMETER_DEFINITIONS), [
            ("Mean Water Level (h)", ("WaterLevel", "h")), ("Significant Wave Height (Hs)", ("SigWaveHeight", "Hs")),
            ("Maximum Wave Height (Hmax)", ("MaxWaveHeight", "Hmax")),
            ("Maximum Elevation Above Mean (ETAMax)", ("ETAMax", "ETAMAX")),
            ("Minimum Elevation Below Mean (ETAMin)", ("ETAMin", "ETAMIN")), ("Mean Period (T1)", ("MeanWavePeriod", "T1")),
            ("Mean Zero Up-Crossing Period (Tz)", ("ZeroUpPeriod", "Tz")), ("Spectral Peak Period (Tp)", ("SpecPeakPeriod", "Tp")),
            ("Peak Direction", ("PeakDirection",)), ("Peak Frequency", ("PeakFrequency",)), ("Mean Direction", ("MeanDirection",))])
        self.assertEqual(self.defs(CURRENT_PARAMETER_DEFINITIONS), [
            ("Sensor Heading (Dir)", ("SensorHeading", "Dir", "D")), ("Mean X Velocity (U)", ("VelocityEast", "U")),
            ("Mean Y Velocity (V)", ("VelocityNorth", "V")), ("Current Direction", ("CurrentDirection",)),
            ("Current Speed", ("CurrentSpeed",))])
        self.assertEqual(self.defs(TIDE_PARAMETER_DEFINITIONS), [
            ("Mean Water Level (p)", ("Depth", "p")), ("Depth Standard Deviation (pd)", ("DepthSD", "pd")),
            ("Mean Temperature (T)", ("Temperature", "T")), ("Temperature Standard Deviation (Td)", ("TemperatureSD", "Td")),
            ("Mean Conductivity (C)", ("Conductivity", "C")), ("Conductivity Standard Deviation (Cd)", ("ConductivitySD", "Cd")),
            ("Mean Turbidity (O)", ("Turbidity", "O")), ("Turbidity Standard Deviation (Od)", ("TurbiditySD", "Od"))])


class Parse730DTests(unittest.TestCase):
    def test_fixture(self):
        tide, wave = replay(ROOT / "data" / "730D.txt", Parse730DParser())
        self.assertEqual([(tide.kind, tide.source_format), (wave.kind, wave.source_format)], [("tide", "730D"), ("wave", "730D")])
        self.assertAlmostEqual(tide.value("Depth"), 16.82130413140866, delta=1e-9)
        self.assertAlmostEqual(wave.value("MaxWaveHeight"), 0.976042996509246, delta=1e-9)
        vec = derive_current_vector(wave)  # 730D: no +90
        self.assertAlmostEqual(vec["direction"], (110.2 + math.degrees(math.atan2(-0.006, 0.009))) % 360, delta=1e-9)
        self.assertIsNone(Parse730DParser().parse_line(">", AT))


if __name__ == "__main__":
    unittest.main()
