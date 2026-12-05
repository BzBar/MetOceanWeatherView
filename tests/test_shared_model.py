"""SharedInputModel contract tests (SPEC 2.4, 6.A InputSnapshot fields)."""
import threading
import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from current_snapshot import CURRENT_HISTORY_SIZE, CurrentSnapshot
from motion import MotionRecord
from shared_model import InputSnapshot, MotionSnapshot, SharedInputModel, WaveTideSnapshot
from weather_snapshot import WeatherSnapshot

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def weather():
    return WeatherSnapshot(observed_at=datetime(2000, 8, 10), version=1, wind_speed_1=8.8,
                           wind_direction_1=255.8, wind_gust_1=7.7, wind_speed_2=6.0,
                           wind_direction_2=236.0, wind_gust_2=5.8, temperature=29.5,
                           humidity=67.0, pressure=None, rainfall=0.0, raw_message="raw")


def wt(kind, i=0):
    return SimpleNamespace(kind=kind, received_at=T0 + timedelta(seconds=i), i=i)


def display(levels=("deepest", "middle", "surface")):
    vals = {"deepest": (0.1, 49.0), "middle": (0.2, 90.0), "surface": (0.3, 180.0)}
    return SimpleNamespace(rose={k: SimpleNamespace(depth=1.0, speed=vals[k][0], direction=vals[k][1])
                                 for k in levels})


class InitialStateTests(unittest.TestCase):
    def test_defaults(self):
        s = SharedInputModel().snapshot()
        self.assertIsInstance(s, InputSnapshot)
        self.assertEqual(s.connection_status, "not_started")
        self.assertIsNone(s.weather)
        self.assertIsNone(s.last_update_utc)
        self.assertEqual(s.wave_tide, WaveTideSnapshot())
        self.assertEqual(s.current, CurrentSnapshot())
        self.assertEqual(s.motion, MotionSnapshot())
        for d in (s.wave_tide, s.current, s.motion):
            self.assertEqual(d.status, "not_started")
        with self.assertRaises(FrozenInstanceError):
            s.connection_status = "x"


class WeatherTests(unittest.TestCase):
    def test_raw_message_does_not_touch_weather_time(self):
        m = SharedInputModel()
        m.publish_raw_message("abc", T0)
        s = m.snapshot()
        self.assertEqual((s.latest_raw_message, s.last_update_utc), ("abc", T0))
        self.assertIsNone(s.last_weather_update_utc)
        self.assertEqual(m.version, 1)
        m.publish_raw_message("bad", T0)
        self.assertEqual(m.version, 2)
        self.assertEqual(m.raw_message, "bad")

    def test_publish_weather_stamps_now_utc(self):
        m = SharedInputModel()
        before = datetime.now(timezone.utc)
        m.publish_weather(weather())
        s = m.snapshot()
        self.assertEqual(s.weather, weather())
        self.assertLessEqual(before, s.last_weather_update_utc)
        self.assertLess((datetime.now(timezone.utc) - s.last_weather_update_utc).total_seconds(), 2)

    def test_status_and_error(self):
        m = SharedInputModel()
        m.set_connection_status("connected")
        self.assertEqual(m.snapshot().connection_status, "connected")
        m.set_error("boom")
        s = m.snapshot()
        self.assertEqual((s.connection_status, s.last_error), ("error", "boom"))


class WaveTideTests(unittest.TestCase):
    def test_publish_and_cap_360(self):
        m = SharedInputModel()
        for i in range(400):
            m.publish_wave_tide(wt("wave", i))
            m.publish_wave_tide(wt("tide", i))
        m.publish_wave_tide(wt("other", 999))
        s = m.snapshot().wave_tide
        self.assertEqual(s.status, "connected")
        self.assertEqual(len(s.wave_history), 360)
        self.assertEqual(len(s.tide_history), 360)
        self.assertEqual(s.wave_history[0].i, 40)
        self.assertEqual((s.latest_wave.i, s.latest_tide.i), (399, 399))
        self.assertEqual(s.last_update_utc, T0 + timedelta(seconds=399))

    def test_status(self):
        m = SharedInputModel()
        m.set_wave_tide_status("error", "bad")
        s = m.snapshot().wave_tide
        self.assertEqual((s.status, s.error), ("error", "bad"))


class CurrentTests(unittest.TestCase):
    def test_requires_tz_aware(self):
        with self.assertRaises(ValueError):
            SharedInputModel().publish_current(object(), display(), datetime(2026, 1, 1))

    def test_history_row_and_cap(self):
        m = SharedInputModel()
        for i in range(35):
            m.publish_current("rec", display(), T0 + timedelta(seconds=i))
        s = m.snapshot().current
        self.assertEqual(CURRENT_HISTORY_SIZE, 30)
        self.assertEqual(len(s.history), 30)
        self.assertEqual(s.history[-1], (T0.timestamp() + 34, 0.1, 49.0, 0.2, 90.0, 0.3, 180.0))
        self.assertEqual(s.status, "connected")
        self.assertEqual(s.latest.received_at, T0 + timedelta(seconds=34))
        self.assertEqual(s.last_update_utc, T0 + timedelta(seconds=34))

    def test_no_row_without_all_depths(self):
        m = SharedInputModel()
        m.publish_current("rec", display(("deepest", "surface")), T0)
        s = m.snapshot().current
        self.assertEqual(s.history, ())
        self.assertEqual(s.latest.record, "rec")

    def test_status(self):
        m = SharedInputModel()
        m.set_current_status("error", "5050")
        s = m.snapshot().current
        self.assertEqual((s.status, s.error), ("error", "5050"))


def mrec(settled):
    return MotionRecord(heave=0.0, pitch=0.0, roll=0.0, settled=settled, received_at=T0)


class MotionTests(unittest.TestCase):
    def test_counts(self):
        m = SharedInputModel()
        m.publish_motion(mrec(True))
        m.publish_motion(mrec(False))
        m.reject_motion()
        s = m.snapshot().motion
        self.assertEqual((s.valid_count, s.unsettled_count, s.rejected_count), (2, 1, 1))
        self.assertEqual((s.status, s.last_update_utc), ("connected", T0))
        self.assertEqual(m.take_motion_minute(T0).count, 2)
        self.assertEqual(m.snapshot().motion.last_minute_summary.count, 2)
        m.set_motion_status("timeout", "Timeout after 5 seconds")
        self.assertEqual(m.snapshot().motion.error, "Timeout after 5 seconds")


class ConcurrencyTests(unittest.TestCase):
    def test_writers_and_readers(self):
        m = SharedInputModel()
        errors, stop = [], threading.Event()

        def writer(k):
            try:
                for i in range(500):
                    m.publish_raw_message(f"{k}-{i}", T0)
                    m.publish_wave_tide(wt("wave" if i % 2 else "tide", i))
                    m.publish_current("rec", display(), T0 + timedelta(seconds=i))
                    m.publish_motion(mrec(bool(i % 2)))
            except Exception as e:  # pragma: no cover
                errors.append(e)

        def reader():
            try:
                while not stop.is_set():
                    s = m.snapshot()
                    assert len(s.wave_tide.wave_history) <= 360
                    assert len(s.current.history) <= 30
            except Exception as e:  # pragma: no cover
                errors.append(e)

        readers = [threading.Thread(target=reader) for _ in range(3)]
        writers = [threading.Thread(target=writer, args=(k,)) for k in range(4)]
        for t in readers + writers:
            t.start()
        for t in writers:
            t.join()
        stop.set()
        for t in readers:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(m.version, 2000)
        self.assertEqual(m.snapshot().motion.valid_count, 2000)
        self.assertEqual(m.snapshot().motion.unsettled_count, 1000)


if __name__ == "__main__":
    unittest.main()
