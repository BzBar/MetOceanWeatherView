"""24 h weather history, pressure tendency, /api/history endpoints (PHASE3_DESIGN §2, §6; T23)."""
import http.client
import json
import threading
import unittest
from datetime import datetime, timedelta, timezone

from history import WeatherHistory
from shared_model import SharedInputModel
from wave_tide import WaveTideField, WaveTideRecord
from weather_snapshot import WeatherSnapshot
from web_dashboard import LocalWebDashboard

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
E0 = T0.timestamp()
H = 3600.0


def wx(sec, pressure=1000.0, version=1, rain=0.0):
    return WeatherSnapshot(observed_at=T0 + timedelta(seconds=sec), version=version, wind_speed_1=1.0,
                           wind_direction_1=2.0, wind_gust_1=3.0, wind_speed_2=4.0, wind_direction_2=5.0,
                           wind_gust_2=6.0, temperature=20.0, humidity=50.0, pressure=pressure,
                           rainfall=rain, raw_message="RAW-SECRET")


def tendency(delta, hours=3.0):
    h = WeatherHistory()
    h.add(wx(0, 1000.0))
    for sec in range(600, int(hours * H), 600):  # continuous feed: a gap > 1 h counts as a clock jump
        h.add(wx(sec, 1000.0))
    h.add(wx(hours * H, 1000.0 + delta))
    return h.pressure_tendency(E0 + hours * H)


class HistoryTests(unittest.TestCase):
    def test_row_shape_and_interval(self):
        h = WeatherHistory()
        for s in (0, 5, 9.9, 10, 19, 25):
            h.add(wx(s))
        rows = h.series(86400)
        self.assertEqual([r[0] for r in rows], [E0, E0 + 10, E0 + 25])
        self.assertEqual(rows[0], (E0, 1.0, 4.0, 3.0, 6.0, 2.0, 5.0, 1000.0, 20.0, 50.0, 0.0))

    def test_rainfall_is_last_column(self):
        h = WeatherHistory()
        h.add(wx(0, rain=3.5))
        self.assertEqual(h.series(86400)[0][-1], 3.5)

    def test_out_of_order_and_duplicate_skipped(self):
        h = WeatherHistory()
        for s in (100, 100, 50, 0, 110):
            h.add(wx(s))
        self.assertEqual([r[0] for r in h.series(86400)], [E0 + 100, E0 + 110])

    def test_clock_jump_resets(self):
        h = WeatherHistory()
        h.add(wx(0))
        h.add(wx(10 * H))  # glitched future time
        h.add(wx(20))  # clock back to normal must not be locked out
        h.add(wx(30))
        self.assertEqual([r[0] for r in h.series(86400)], [E0 + 20, E0 + 30])

    def test_eviction_and_window(self):
        h = WeatherHistory()
        for s in range(0, 86400 + 3 * 3600, 600):
            h.add(wx(s))
        rows = h.series(86400)
        newest = rows[-1][0]
        self.assertGreaterEqual(rows[0][0], newest - 86400)
        self.assertEqual(len(h._rows), len(rows))  # nothing older than 24 h kept
        self.assertEqual(len(h.series(3 * 3600)), 3 * 6 + 1)

    def test_tendency_boundaries(self):
        self.assertEqual(tendency(1.0)["state"], "steady")
        self.assertEqual(tendency(1.1)["state"], "rising")
        self.assertEqual(tendency(-1.0)["state"], "steady")
        self.assertEqual(tendency(-1.1)["state"], "falling")
        self.assertFalse(tendency(-2.9)["rapid_fall"])
        t = tendency(-3.0)
        self.assertEqual((t["state"], t["rapid_fall"], t["delta_hpa"]), ("falling", True, -3.0))

    def test_tendency_building(self):
        for t in (tendency(-5.0, hours=2.0), WeatherHistory().pressure_tendency(E0)):
            self.assertEqual(t, {"state": "building", "delta_hpa": None, "rapid_fall": False})

    def test_tendency_skips_missing_pressure(self):
        h = WeatherHistory()
        h.add(wx(0, 1000.0))
        for sec in range(600, 3 * 3600, 600):
            h.add(wx(sec, None))
        h.add(wx(3 * H, None))
        self.assertEqual(h.pressure_tendency(E0 + 3 * H)["state"], "building")

    def test_thread_safety(self):
        h = WeatherHistory()

        def worker(k):
            for i in range(300):
                h.add(wx(k * 100000 + i * 10))
                h.series(86400)
                h.pressure_tendency()
        threads = [threading.Thread(target=worker, args=(k,)) for k in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        times = [r[0] for r in h.series(10 ** 9)]
        self.assertEqual(times, sorted(times))


def wave(sec, hs):
    return WaveTideRecord("wave", "MidasDWR", T0 + timedelta(seconds=sec), (
        WaveTideField("SigWaveHeight", hs, "m"), WaveTideField("MaxWaveHeight", hs * 1.6, "m"),
        WaveTideField("SpecPeakPeriod", 8.0, "s")))


class HistoryEndpoints(unittest.TestCase):
    def setUp(self):
        self.model = SharedInputModel()
        for s in (0, 10, 20):
            self.model.publish_weather(wx(s))
        self.model.publish_wave_tide(wave(0, 1.0))
        d = LocalWebDashboard(self.model, "127.0.0.1", 0)
        d.start()
        self.addCleanup(d.stop)
        self.host, self.port = d.address.removeprefix("http://").rsplit(":", 1)

    def get(self, path):
        c = http.client.HTTPConnection(self.host, int(self.port), timeout=5)
        try:
            c.request("GET", path)
            r = c.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            c.close()

    def test_history_shapes(self):
        for path, window in (("/api/history/3h", 10800), ("/api/history/24h", 86400)):
            status, headers, body = self.get(path)
            self.assertEqual(status, 200)
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assertNotIn(b" ", body)  # compact
            self.assertNotIn(b"RAW-SECRET", body)
            data = json.loads(body)
            self.assertEqual(set(data), {"window_s", "weather", "wave"})
            self.assertEqual(data["window_s"], window)
            self.assertEqual(len(data["weather"]), 3)
            self.assertEqual(len(data["weather"][0]), 11)  # rainfall appended last
            self.assertEqual(data["wave"], [[E0, 1.0, 1.6, 8.0]])

    def test_wave_filtered_by_window(self):
        self.model.publish_wave_tide(wave(4 * 3600, 2.0))
        data = json.loads(self.get("/api/history/3h")[2])
        self.assertEqual([r[1] for r in data["wave"]], [2.0])
        data = json.loads(self.get("/api/history/24h")[2])
        self.assertEqual([r[1] for r in data["wave"]], [1.0, 2.0])

    def test_exact_paths_and_modern_tendency(self):
        for path in ("/api/history", "/api/history/3h/", "/api/history/12h", "/api/history/3h?x=1"):
            self.assertEqual(self.get(path)[0], 404)
        self.assertEqual(json.loads(self.get("/api/modern")[2])["pressure_tendency"]["state"], "building")
        self.assertNotIn("pressure_tendency", json.loads(self.get("/api/state")[2]))


if __name__ == "__main__":
    unittest.main()
