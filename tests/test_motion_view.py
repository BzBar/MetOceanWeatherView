"""motion_view: 6.A MV / 6.B 4.5 MOTION block."""
import unittest
from datetime import timedelta

from config import OperationalLimits
from motion import MotionRecord, MotionSnapshot, parse_tss1_line
from motion_fixtures import GOLDEN_40, T0, golden_times
from motion_view import motion_view
from shared_model import SharedInputModel

LAST = T0 + timedelta(milliseconds=3900)


def golden_state():
    m = SharedInputModel()
    for line, t in zip(GOLDEN_40, golden_times()):
        r = parse_tss1_line(line, t)
        m.publish_motion(r) if r else m.reject_motion()
    return m


def rec(t, roll=0.0):
    return MotionRecord(heave=0.0, pitch=0.0, roll=roll, settled=True, received_at=t)


class LimitsTests(unittest.TestCase):
    def test_last_exceed_uses_limits_and_ignores_missing_axis(self):
        m = SharedInputModel()
        for i, roll in enumerate((1.0, 6.0, 1.0, 1.0)):
            m.publish_motion(rec(T0 + timedelta(seconds=i), roll=roll))
        st = m.snapshot().motion
        lim = lambda **k: OperationalLimits(0.8, k)
        self.assertEqual(motion_view(st, now=T0, limits=lim(RollLimit=5.0))["cap437"]["last_exceed_utc"],
                         (T0 + timedelta(seconds=1)).isoformat())
        self.assertIsNone(motion_view(st, now=T0, limits=lim(PitchLimit=5.0))["cap437"]["last_exceed_utc"])
        self.assertIsNone(motion_view(st, now=T0)["cap437"]["last_exceed_utc"])

    def test_modern_payload_passes_ini_limits(self):
        # end to end: the [Operational_Limits] limits given to modern_payload reach cap437.last_exceed_utc
        from web_dashboard import modern_payload
        m = SharedInputModel()
        for i, roll in enumerate((1.0, 6.0, 1.0, 1.0)):
            m.publish_motion(rec(T0 + timedelta(seconds=i), roll=roll))
        fresh = {"met": 60, "wave_tide": 60, "current": 60, "motion": 60}
        on = modern_payload(m, None, "", fresh, OperationalLimits(0.8, {"RollLimit": 5.0}))["motion"]["cap437"]
        self.assertEqual(on["last_exceed_utc"], (T0 + timedelta(seconds=1)).isoformat())
        self.assertEqual(on["window_seconds"], 600)
        self.assertIsNone(modern_payload(m, None, "", fresh)["motion"]["cap437"]["last_exceed_utc"])


class MotionViewTests(unittest.TestCase):
    def test_none_state(self):
        self.assertIsNone(motion_view(None))

    def test_not_started(self):
        v = motion_view(MotionSnapshot(), now=T0)
        self.assertEqual(v, {
            "status": "not_started", "error": None, "source_format": None, "age_seconds": None,
            "stale": True, "freshness_threshold_seconds": 60.0, "last_update_time": None,
            "latest": None, "logging_enabled": None, "cap437": None,
            "counts": {"valid": 0, "rejected": 0, "unsettled": 0},
            "statistics": {"window": None, "last_minute": None}, "history": []})

    def test_golden_state(self):
        v = motion_view(golden_state().snapshot().motion, 45.0, now=LAST + timedelta(seconds=30))
        self.assertEqual(list(v), ["status", "error", "source_format", "age_seconds", "stale",
                                   "freshness_threshold_seconds", "last_update_time", "latest",
                                   "logging_enabled", "cap437", "counts", "statistics", "history"])
        self.assertEqual((v["status"], v["error"], v["source_format"]), ("connected", None, "TSS1"))
        self.assertEqual((v["age_seconds"], v["stale"], v["freshness_threshold_seconds"]),
                         (30.0, False, 45.0))
        self.assertEqual(v["last_update_time"], "00:00:03 UTC")
        self.assertEqual(v["latest"], {"heave": 0.0, "pitch": -0.41, "roll": 1.42,
                                       "sensor_settled": True,
                                       "received_at": "2026-01-01T00:00:03.900000+00:00"})
        self.assertIsNone(v["logging_enabled"])
        self.assertEqual(v["cap437"], {"text": "CAP 437 (Max over last 0.1 mins)", "entries": 3,
                                       "minutes": 0.05, "roll_min": 1.41, "roll_max": 1.42,
                                       "pitch_max": -0.4, "pitch_min": -0.41, "max_heave": 0.0,
                                       "last_exceed_utc": None, "window_seconds": 600})
        self.assertEqual(v["counts"], {"valid": 39, "rejected": 1, "unsettled": 0})
        self.assertEqual(v["statistics"], {"window": {
            "record_time": "2026-01-01T00:00:03.900000+00:00", "count": 39, "heave_count": 39,
            "heave_avg": 0.0, "heave_min": 0.0, "heave_max": 0.0,
            "pitch_avg": -0.4097, "pitch_min": -0.41, "pitch_max": -0.4,
            "roll_avg": 1.4182, "roll_min": 1.41, "roll_max": 1.42}, "last_minute": None})
        self.assertEqual(v["history"], [
            {"time": f"2026-01-01T00:00:0{s}+00:00", "heave": 0.0, "pitch": -0.41,
             "roll": 1.42} for s in range(3)])  # lines 9, 19, 29

    def test_staleness_and_last_minute(self):
        m = golden_state()
        m.take_motion_minute(T0 + timedelta(minutes=1))
        v = motion_view(m.snapshot().motion, now=LAST + timedelta(seconds=60.5))
        self.assertEqual((v["age_seconds"], v["stale"]), (60.5, True))
        self.assertEqual(v["statistics"]["last_minute"]["record_time"], "2026-01-01T00:01:00+00:00")
        self.assertIsNone(v["statistics"]["window"])
        v = motion_view(m.snapshot().motion, now=LAST - timedelta(seconds=5))  # clock skew
        self.assertEqual((v["age_seconds"], v["stale"]), (0.0, False))


if __name__ == "__main__":
    unittest.main()
