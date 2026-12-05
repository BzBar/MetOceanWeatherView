"""RM Young parser contract (SPEC 4.1.2)."""
import unittest
from datetime import datetime
from pathlib import Path

from rm_young_parser import RMYoungParser

GOLDEN = "20-06-12 09:22:34 008.8 255.8 007.7 006.0 236.0 005.8 029.5 067.0 1006.0 000.0"
DATA = Path(__file__).resolve().parents[1] / "data"


class RMYoungParserTests(unittest.TestCase):
    def test_parses_golden_record(self):
        w = RMYoungParser().parse(GOLDEN, 7)
        self.assertEqual(w.observed_at, datetime(2020, 6, 12, 9, 22, 34))
        self.assertEqual(w.version, 7)
        self.assertEqual((w.wind_speed_1, w.wind_direction_1, w.wind_gust_1), (8.8, 255.8, 7.7))
        self.assertEqual((w.wind_speed_2, w.wind_direction_2, w.wind_gust_2), (6.0, 236.0, 5.8))
        self.assertEqual((w.temperature, w.humidity, w.pressure, w.rainfall), (29.5, 67.0, 1006.0, 0.0))
        self.assertEqual(w.raw_message, GOLDEN)

    def test_missing_pressure_is_none_and_record_kept(self):
        w = RMYoungParser().parse(GOLDEN.replace("1006.0", "******"), 1)
        self.assertIsNone(w.pressure)
        self.assertEqual(w.temperature, 29.5)

    def test_non_finite_is_none(self):
        w = RMYoungParser().parse(GOLDEN.replace("029.5", "nan").replace("067.0", "inf"), 1)
        self.assertIsNone(w.temperature)
        self.assertIsNone(w.humidity)

    def test_real_com3_frame_uses_second_date_format(self):
        raw = "10-08-00 00:34:09   0.0 49.2 0.0 0.0 354.9 0.0 -74.9 -25.0 475.4 0.0\r\n"
        w = RMYoungParser().parse(raw, 3)
        self.assertEqual(w.observed_at, datetime(2000, 8, 10, 0, 34, 9))
        self.assertEqual(w.wind_direction_1, 49.2)
        self.assertEqual(w.rainfall, 0.0)
        self.assertEqual(w.raw_message, raw)

    def test_ambiguous_date_first_format_wins(self):
        w = RMYoungParser().parse(GOLDEN.replace("20-06-12", "10-08-12"), 1)
        self.assertEqual(w.observed_at.date(), datetime(2010, 8, 12).date())

    def test_rejects_wrong_token_count_and_bad_date(self):
        p = RMYoungParser()
        self.assertIsNone(p.parse(GOLDEN + " 1.0", 1))
        self.assertIsNone(p.parse(GOLDEN.rsplit(" ", 1)[0], 1))
        self.assertIsNone(p.parse("", 1))
        self.assertIsNone(p.parse(GOLDEN.replace("20-06-12", "20/06/12"), 1))

    def test_replay_files_parse(self):
        for name in ("RMYoung.txt", "RMYoung_2.txt"):
            lines = (DATA / name).read_text(encoding="utf-8-sig").splitlines()
            self.assertGreaterEqual(len(lines), 2)
            parsed = [RMYoungParser().parse(line, i) for i, line in enumerate(lines)]
            self.assertTrue(all(parsed), name)
        self.assertIsNone(RMYoungParser().parse((DATA / "RMYoung.txt").read_text().splitlines()[0], 1).pressure)


if __name__ == "__main__":
    unittest.main()
