"""TSS1 motion parsing layer (SPEC 4.4)."""
import unittest
from datetime import timedelta

from motion import (DASHBOARD_HISTORY_SIZE, Cap437Window, LineFramer, MotionDashboardHistory,
                    MotionRecord, MotionStatisticsAccumulator, parse_tss1_line)
from motion_fixtures import (CAPTURE_BYTES, CAPTURE_PATH, GLUED_PAIR, GOLDEN_40, GOLDEN_LINE_1,
                             GOLDEN_LINE_2, PARTIAL_LINE, REAL_EXAMPLES, T0, golden_times)
from shared_model import SharedInputModel


def rec(t, heave=0.0, pitch=0.0, roll=0.0, settled=True):
    return MotionRecord(heave=heave, pitch=pitch, roll=roll, settled=settled, received_at=t)


class ParseTests(unittest.TestCase):
    def test_golden_field_mapping(self):
        r = parse_tss1_line(GOLDEN_LINE_1, T0)
        self.assertEqual((r.heave, r.roll, r.pitch, r.settled), (0.0, 1.41, -0.41, True))
        self.assertEqual((r.source_format, r.received_at), ("TSS1", T0))
        r = parse_tss1_line(GOLDEN_LINE_2, T0)  # negative roll glued to status
        self.assertEqual((r.heave, r.roll, r.pitch, r.settled), (-0.1, -25.22, 18.75, True))

    def test_all_real_examples_parse(self):
        for line in REAL_EXAMPLES:
            self.assertIsNotNone(parse_tss1_line(line, T0), line)

    def test_status_other_than_u_is_unsettled(self):
        self.assertFalse(parse_tss1_line(":013D0F  0000S 0141 -0041", T0).settled)

    def test_rejects(self):
        for line in (PARTIAL_LINE, GLUED_PAIR, GOLDEN_LINE_1 + " ", " " + GOLDEN_LINE_1[1:],
                     GOLDEN_LINE_1 + "\r", ":013D0G  0000U 0141 -0041",
                     ":013D0F  0000U 0141 --041", ":013D0F  00-0U 0141 -0041",
                     ":013D0F      U 0141 -0041", ":013D0F  0000  0141 -0041",
                     ":013D0F  0000U 0141x-0041", ""):
            self.assertIsNone(parse_tss1_line(line, T0), repr(line))


class LineFramerTests(unittest.TestCase):
    def test_splits_on_crlf_only_and_keeps_remainder(self):
        f = LineFramer()
        self.assertEqual(f.feed(b"ab\ncd\rx\r"), [])
        self.assertEqual(f.feed(b"\nef\r\ngh"), ["ab\ncd\rx", "ef"])
        self.assertEqual(f.flush(), "gh")
        self.assertIsNone(f.flush())

    def test_split_crlf_across_chunks_and_bad_bytes(self):
        f = LineFramer()
        self.assertEqual(f.feed(b"a\xff\r"), [])
        self.assertEqual(f.feed(b"\n"), ["a�"])
        self.assertIsNone(f.flush())

    def test_capture_file(self):
        data = CAPTURE_PATH.read_bytes()
        self.assertEqual(data, CAPTURE_BYTES)
        f = LineFramer()
        lines = [l for i in range(0, len(data), 7) for l in f.feed(data[i:i + 7])]
        self.assertIsNone(f.flush())
        self.assertEqual(lines[0], PARTIAL_LINE)
        self.assertEqual(lines[-1], GLUED_PAIR)
        parsed = [parse_tss1_line(l, T0) for l in lines]
        self.assertEqual(sum(p is None for p in parsed), 2)
        self.assertEqual(sum(p is not None for p in parsed), 45)


class AccumulatorTests(unittest.TestCase):
    def test_peek_take_and_heave_filter(self):
        a = MotionStatisticsAccumulator()
        a.add(rec(T0, heave=1.0, pitch=1.0, roll=-1.0))
        a.add(rec(T0, heave=-20.5, pitch=2.0, roll=-3.0))
        a.add(rec(T0, heave=20.0, pitch=3.0, roll=-2.0))
        s = a.peek(T0)
        self.assertEqual((s.record_time, s.count, s.heave_count), (T0, 3, 2))
        self.assertEqual((s.heave_avg, s.heave_min, s.heave_max), (10.5, 1.0, 20.0))
        self.assertEqual((s.pitch_avg, s.pitch_min, s.pitch_max), (2.0, 1.0, 3.0))
        self.assertEqual((s.roll_avg, s.roll_min, s.roll_max), (-2.0, -3.0, -1.0))
        self.assertEqual(a.take(T0), s)
        e = a.peek(T0)
        self.assertEqual((e.count, e.heave_count, e.pitch_avg, e.heave_max), (0, 0, None, None))

    def test_average_rounded_to_4(self):
        a = MotionStatisticsAccumulator()
        for p in (1.0, 1.0, 2.0):
            a.add(rec(T0, pitch=p))
        self.assertEqual(a.peek(T0).pitch_avg, 1.3333)


class HistoryAndCapTests(unittest.TestCase):
    def test_history_one_point_per_second_latest_sample_held_back(self):
        h = MotionDashboardHistory()
        h.add(rec(T0, pitch=1.0))
        h.add(rec(T0 + timedelta(milliseconds=900), pitch=2.0))
        self.assertEqual(h.points(), ())
        h.add(rec(T0 + timedelta(seconds=3), pitch=3.0))  # gap: no interpolation
        self.assertEqual([p.pitch for p in h.points()], [2.0])
        self.assertEqual(DASHBOARD_HISTORY_SIZE, 60)
        for i in range(4, 100):
            h.add(rec(T0 + timedelta(seconds=i), pitch=float(i)))
        pts = h.points()
        self.assertEqual(len(pts), 60)
        self.assertEqual((pts[0].pitch, pts[-1].pitch), (39.0, 98.0))

    def test_cap437_cells_ring(self):
        c = Cap437Window()
        self.assertIsNone(c.snapshot())
        c.add(rec(T0, heave=-1.5, pitch=2.0, roll=-3.0))
        c.add(rec(T0 + timedelta(milliseconds=500), heave=25.0, pitch=-1.0, roll=4.0))
        c.add(rec(T0 + timedelta(seconds=1), heave=0.5, pitch=9.0, roll=9.0))
        s = c.snapshot()
        self.assertEqual((s.entries, s.text), (1, "CAP 437 (Max over last 0.0 mins)"))
        self.assertEqual((s.roll_min, s.roll_max, s.pitch_max, s.pitch_min, s.max_heave),
                         (-3.0, 4.0, 2.0, -1.0, 1.5))
        for i in range(2, 700):
            c.add(rec(T0 + timedelta(seconds=i)))
        s = c.snapshot()
        self.assertEqual((s.entries, s.minutes, s.text), (600, 10.0, "CAP 437 (Max over last 10.0 mins)"))
        self.assertEqual((s.roll_min, s.max_heave), (0.0, 0.0))

    def test_last_exceed(self):
        c = Cap437Window()
        for i in range(5):
            c.add(rec(T0 + timedelta(seconds=i), heave=0.5, pitch=1.0, roll=1.0))
        c.add(rec(T0 + timedelta(seconds=5), pitch=-4.0))
        c.add(rec(T0 + timedelta(seconds=6), roll=5.0))
        c.add(rec(T0 + timedelta(seconds=7)))
        c.add(rec(T0 + timedelta(seconds=8)))  # closes second 7; second 8 stays pending
        self.assertIsNone(c.last_exceed(10.0, 10.0, 10.0))
        self.assertEqual(c.last_exceed(3.0, 10.0, 10.0), T0 + timedelta(seconds=5))
        self.assertEqual(c.last_exceed(3.0, 4.0, 10.0), T0 + timedelta(seconds=6))
        self.assertEqual(c.last_exceed(None, None, 0.4), T0 + timedelta(seconds=4))  # heave, newest of 0..4
        self.assertIsNone(c.last_exceed(None, None, None))
        self.assertEqual(c.snapshot().last_exceed(3.0, 10.0, 10.0), T0 + timedelta(seconds=5))

    def test_last_exceed_drops_out_after_window_rolls(self):
        c = Cap437Window()
        c.add(rec(T0, roll=9.0))
        for i in range(1, 602):
            c.add(rec(T0 + timedelta(seconds=i)))
        self.assertIsNone(c.last_exceed(None, 5.0, None))


class GoldenReplayTests(unittest.TestCase):
    def test_first_40_lines_with_100ms_spacing(self):
        m = SharedInputModel()
        for line, t in zip(GOLDEN_40, golden_times()):
            r = parse_tss1_line(line, t)
            m.publish_motion(r) if r else m.reject_motion()
        s = m.snapshot().motion
        self.assertEqual((s.valid_count, s.rejected_count, s.unsettled_count), (39, 1, 0))
        w = s.current_window
        self.assertEqual((w.count, w.heave_count), (39, 39))
        self.assertEqual((w.heave_avg, w.heave_min, w.heave_max), (0.0, 0.0, 0.0))
        self.assertEqual((w.pitch_avg, w.pitch_min, w.pitch_max), (-0.4097, -0.41, -0.4))
        self.assertEqual((w.roll_avg, w.roll_min, w.roll_max), (1.4182, 1.41, 1.42))
        self.assertEqual((s.cap437.entries, s.cap437.text), (3, "CAP 437 (Max over last 0.1 mins)"))
        self.assertEqual(len(s.dashboard_history), 3)
        self.assertEqual((s.latest.pitch, s.latest.roll), (-0.41, 1.42))
        self.assertIsNone(s.last_minute_summary)
        t1 = T0 + timedelta(minutes=1)
        summary = m.take_motion_minute(t1)
        self.assertEqual((summary.record_time, summary.count, summary.pitch_avg), (t1, 39, -0.4097))
        s = m.snapshot().motion
        self.assertEqual(s.last_minute_summary, summary)
        self.assertIsNone(s.current_window)


if __name__ == "__main__":
    unittest.main()
