"""T33: demo-only synthetic history."""
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from demo_seed import seed
from shared_model import SharedInputModel
from weather_snapshot import WeatherSnapshot
from web_dashboard import history_payload

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
SENSOR = datetime(2020, 3, 1, 10, 0, 0)  # demo replay sensor clock, naive


def real(sec=0, pressure=1008.0, rain=0.0):
    return WeatherSnapshot(observed_at=SENSOR + timedelta(seconds=sec), version=1, wind_speed_1=10.0,
                           wind_direction_1=180.0, wind_gust_1=12.0, wind_speed_2=10.0, wind_direction_2=185.0,
                           wind_gust_2=12.0, temperature=29.0, humidity=70.0, pressure=pressure, rainfall=rain,
                           raw_message="RAW")


def seeded(hours=24, first=None):
    m = SharedInputModel()
    seed(m, hours, 4.27, NOW)
    m.publish_weather(first or real())
    return m


class DemoSeed(unittest.TestCase):
    def test_weather_backfill_precedes_first_real_sample_without_reset(self):
        rows = seeded().weather_history.series(86400)
        e = SENSOR.replace(tzinfo=timezone.utc).timestamp()
        self.assertEqual(rows[-1][0], e)
        self.assertEqual(len(rows), 1441)
        self.assertAlmostEqual(rows[0][0], e - 86400 + 60, delta=61)
        self.assertTrue(all(b[0] > a[0] for a, b in zip(rows, rows[1:])))
        m = seeded()
        m.publish_weather(real(10))
        self.assertGreater(len(m.weather_history.series(86400)), 1400)  # no reset

    def test_weather_shapes(self):
        rows = seeded().weather_history.series(86400)
        self.assertTrue(all(len(r) == 11 for r in rows))
        peak = max(r[1] for r in rows)
        self.assertTrue(25 <= peak <= 35, peak)
        self.assertTrue(all(max(r[3], r[4]) >= max(r[1], r[2]) * 0.99 for r in rows[:-1]))
        self.assertTrue(all(26 <= r[8] <= 32 and 55 <= r[9] <= 90 for r in rows[:-1]))
        self.assertEqual(rows[-1][7], 1008.0)  # anchored to the real sample
        self.assertAlmostEqual(rows[-1][7] - rows[-1 - 180][7], -2.0, delta=0.4)  # last 3 h
        self.assertGreater(max(r[7] for r in rows) - min(r[7] for r in rows), 2.0)

    def test_rain_has_two_showers(self):
        rain = [r[10] for r in seeded().weather_history.series(86400)]
        steps = [b - a for a, b in zip(rain, rain[1:])]
        wet = [i for i, d in enumerate(steps) if d > 0.01]
        groups = 1 + sum(1 for a, b in zip(wet, wet[1:]) if b - a > 30)
        self.assertEqual(groups, 2)
        self.assertTrue(all(d >= 0 for d in steps[:-1]))

    def test_pressure_tendency_falling(self):
        self.assertEqual(seeded().weather_history.pressure_tendency()["state"], "falling")

    def test_wave_tide_history(self):
        wt = seeded().snapshot().wave_tide
        self.assertEqual((len(wt.wave_history), len(wt.tide_history)), (144, 144))
        self.assertEqual(wt.wave_history[-1].received_at, NOW)
        hs = [r.value("SigWaveHeight") for r in wt.wave_history]
        self.assertTrue(0.4 <= min(hs) < 0.8 and 1.1 < max(hs) <= 1.5, (min(hs), max(hs)))
        self.assertTrue(all(r.value("MaxWaveHeight") > r.value("SigWaveHeight") for r in wt.wave_history))
        self.assertTrue(all(4 <= r.value("SpecPeakPeriod") <= 7 for r in wt.wave_history))
        lv = [r.value("Depth") - 4.27 for r in wt.tide_history]
        self.assertGreater(max(lv) - min(lv), 2.0)  # semi-diurnal swing
        self.assertEqual(len(history_payload(seeded(), 86400)["wave"]), 144)

    def test_latest_weather_available_before_first_real_sample(self):
        m = SharedInputModel()
        seed(m, 24, 4.27, NOW)
        self.assertEqual(m.snapshot().weather.pressure, 1010.0)
        self.assertEqual(m.weather_history.series(86400), [])

    def test_current_history(self):
        h = seeded().snapshot().current.history
        self.assertEqual(len(h), 30)
        self.assertTrue(all(len(r) == 7 and 0.1 <= r[1] <= 0.8 and 0.1 <= r[5] <= 0.8 for r in h))
        self.assertEqual(h[-1][0], NOW.timestamp())

    def test_deterministic(self):
        a, b = seeded().weather_history.series(86400), seeded().weather_history.series(86400)
        self.assertEqual(a, b)

    def test_hours_scale_and_invalid(self):
        self.assertEqual(len(seeded(6).weather_history.series(86400)), 361)
        self.assertEqual(len(seeded(6).snapshot().wave_tide.wave_history), 36)

    def test_unseeded_model_untouched(self):
        m = SharedInputModel()
        m.publish_weather(real())
        self.assertEqual(len(m.weather_history.series(86400)), 1)
        self.assertEqual(m.snapshot().wave_tide.wave_history, ())


if __name__ == "__main__":
    unittest.main()
