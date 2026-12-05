"""One-minute Meteorology summary (SPEC 4.1.4)."""
import unittest
from dataclasses import replace
from datetime import datetime

from met_minute_collector import MetMinuteCollector
from meteorological_statistics import MeteorologicalStatisticsAccumulator
from weather_snapshot import WeatherSnapshot

T = datetime(2020, 6, 12, 9, 23, 0)
BASE = WeatherSnapshot(observed_at=T, version=1, wind_speed_1=8.0, wind_direction_1=350.0, wind_gust_1=9.0,
                       wind_speed_2=6.0, wind_direction_2=90.0, wind_gust_2=7.0, temperature=29.0,
                       humidity=60.0, pressure=1010.0, rainfall=0.5, raw_message="raw")


class AccumulatorTests(unittest.TestCase):
    def test_averages_circular_mean_gust_max_and_rain_sum(self):
        acc = MeteorologicalStatisticsAccumulator()
        acc.accumulate(BASE, True, True)
        acc.accumulate(replace(BASE, wind_speed_1=10.0, wind_direction_1=30.0, wind_gust_1=12.0,
                               wind_gust_2=None, temperature=31.0, pressure=1012.0, rainfall=1.0), True, True)
        s = acc.take(T)
        self.assertEqual(s.record_time, T)
        self.assertEqual((s.no_of_wind, s.no_of_misc), (2, 2))
        self.assertAlmostEqual(s.ws1_average, 9.0, delta=1e-9)
        self.assertAlmostEqual(s.wd1_mean, 10.0, delta=1e-9)  # mean of 350 and 30 across north
        self.assertAlmostEqual(s.wd2_mean, 90.0, delta=1e-9)
        self.assertEqual((s.wg1_max, s.wg2_max), (12.0, 7.0))
        self.assertAlmostEqual(s.temperature_average, 30.0, delta=1e-9)
        self.assertAlmostEqual(s.pressure_average, 1011.0, delta=1e-9)
        self.assertAlmostEqual(s.humidity_average, 60.0, delta=1e-9)
        self.assertAlmostEqual(s.rainfall, 1.5, delta=1e-9)

    def test_mean_normalised_to_0_360(self):
        acc = MeteorologicalStatisticsAccumulator()
        acc.accumulate(replace(BASE, wind_direction_1=270.0), True, False)
        self.assertAlmostEqual(acc.take(T).wd1_mean, 270.0, delta=1e-9)

    def test_zero_counts_give_none_and_take_resets(self):
        acc = MeteorologicalStatisticsAccumulator()
        acc.accumulate(BASE, False, True)
        s = acc.take(T)
        self.assertIsNone(s.ws1_average)
        self.assertIsNone(s.wd1_mean)
        self.assertIsNone(s.wg1_max)
        self.assertAlmostEqual(s.temperature_average, 29.0, delta=1e-9)
        s = acc.take(T)
        self.assertEqual((s.no_of_wind, s.no_of_misc), (0, 0))
        self.assertIsNone(s.temperature_average)
        self.assertIsNone(s.pressure_average)
        self.assertEqual(s.rainfall, 0.0)


class CollectorTests(unittest.TestCase):
    def test_flags_from_raw_and_pressure_available(self):
        c = MetMinuteCollector()
        raw = replace(BASE, wind_speed_1=None, wind_speed_2=None, pressure=None)
        c.observe(raw, BASE)
        self.assertEqual(c.sample_count, 1)
        s = c.take(T)
        self.assertEqual((s.no_of_wind, s.no_of_misc), (0, 1))
        self.assertFalse(s.pressure_available)
        self.assertEqual(c.sample_count, 0)

        c.observe(replace(raw, wind_speed_2=1.0, temperature=None, humidity=None), BASE)
        s = c.take(T)
        self.assertEqual((s.no_of_wind, s.no_of_misc), (1, 0))

        c.observe(replace(raw, pressure=1006.0), BASE)
        self.assertTrue(c.take(T).pressure_available)


if __name__ == "__main__":
    unittest.main()
