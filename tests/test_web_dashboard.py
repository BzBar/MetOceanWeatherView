"""Web dashboard backend: HTTP surface and /api/state payload (SPEC 6.B §3, §4, §13)."""
import http.client
import json
import time
import unittest
from unittest import mock
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import urlopen

from adcp_fixtures import GOLDEN_FRAME
from current_adcp import awac_layout, build_display, derive_setup, parse_awac
from motion import parse_tss1_line
from motion_fixtures import GOLDEN_LINE_1
from shared_model import SharedInputModel
from wave_tide import MidasDWRParser
from weather_snapshot import WeatherSnapshot
from web_dashboard import (LocalWebDashboard, _age_seconds, _current_payload,
                           _wave_tide_record_payload, snapshot_payload)

SVF = Path(__file__).resolve().parents[1] / "data" / "MidasDWR_261102102133_SVF.txt"
AT = datetime(2026, 11, 2, 10, 22, tzinfo=timezone.utc)


def _weather(observed_at=None):
    return WeatherSnapshot(
        observed_at=observed_at or datetime.now(timezone.utc), version=1,
        wind_speed_1=8.8, wind_direction_1=255.8, wind_gust_1=7.7,
        wind_speed_2=6.0, wind_direction_2=236.0, wind_gust_2=5.8,
        temperature=29.5, humidity=67.0, pressure=None, rainfall=0.0, raw_message="raw")


def _svf_records():
    parser = MidasDWRParser()
    with open(SVF, newline="") as f:
        return [r for r in (parser.parse_line(line, AT) for line in f) if r is not None]


def _publish_current(model, received_at):
    setup = derive_setup(6.8, 2.0, 2.0, 30)
    record = parse_awac(GOLDEN_FRAME, setup, awac_layout(30))
    model.publish_current(record, build_display(record, setup), received_at)


def _full_model():
    model = SharedInputModel()
    model.publish_raw_message("raw line", datetime.now(timezone.utc))
    model.set_error("raw failure detail")
    model.publish_weather(_weather())
    tide_a, block_a = _svf_records()[:2]
    model.publish_wave_tide(tide_a)
    model.publish_wave_tide(block_a)
    _publish_current(model, AT)
    model.publish_motion(parse_tss1_line(GOLDEN_LINE_1, AT))
    return model


class SpecTests(unittest.TestCase):
    """The four tests of SPEC 6.B §13."""

    def test_snapshot_payload_weather(self):
        model = SharedInputModel()
        model.publish_weather(_weather())
        weather = snapshot_payload(model)["weather"]
        self.assertEqual(weather["wind_speed_1"], 8.8)
        self.assertEqual(weather["wind_direction_1"], 255.8)
        self.assertIsNone(weather["pressure"])

    def test_payload_serialises_without_raw(self):
        model = SharedInputModel()
        model.publish_raw_message("raw", datetime.now(timezone.utc))
        model.publish_weather(_weather())
        self.assertNotIn("raw", json.dumps(snapshot_payload(model)))

    def test_data_age_tracks_published_weather_not_raw(self):
        model = SharedInputModel()
        model.publish_raw_message("raw", datetime.now(timezone.utc))
        self.assertIsNone(snapshot_payload(model)["data_age_seconds"])
        model.publish_weather(_weather(datetime(2000, 1, 1)))
        self.assertLess(snapshot_payload(model)["data_age_seconds"], 2)
        before = model.snapshot().last_weather_update_utc
        model.publish_raw_message("raw", datetime.now(timezone.utc) + timedelta(hours=1))
        self.assertEqual(model.snapshot().last_weather_update_utc, before)

    def test_local_server_serves_page_and_state(self):
        model = SharedInputModel()
        model.publish_weather(_weather())
        dashboard = LocalWebDashboard(model, "127.0.0.1", 0)
        dashboard.start()
        try:
            with urlopen(dashboard.address + "/classic", timeout=5) as r:
                self.assertIn("METRTGEN2 / LOCAL READ-ONLY VIEW", r.read().decode("utf-8"))
            with urlopen(dashboard.address + "/api/state", timeout=5) as r:
                body = r.read().decode("utf-8")
            self.assertIn('"wind_speed_1":8.8', body)
            self.assertNotIn("raw", body)
        finally:
            dashboard.stop()


class HttpSurfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dashboard = LocalWebDashboard(_full_model(), "127.0.0.1", 0)
        cls.dashboard.start()
        cls.host, cls.port = cls.dashboard.address.removeprefix("http://").rsplit(":", 1)

    @classmethod
    def tearDownClass(cls):
        cls.dashboard.stop()

    def request(self, method, path):
        conn = http.client.HTTPConnection(self.host, int(self.port), timeout=5)
        try:
            conn.request(method, path)
            r = conn.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            conn.close()

    def test_root_html_headers(self):
        status, headers, body = self.request("GET", "/classic")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "text/html; charset=utf-8")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(int(headers["Content-Length"]), len(body))
        self.assertIn("<title>MetRTGen2 | Meteorology</title>", body.decode("utf-8"))

    def test_state_compact_json_headers(self):
        status, headers, body = self.request("GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(int(headers["Content-Length"]), len(body))
        text = body.decode("utf-8")
        self.assertNotIn(", ", text)
        self.assertNotIn('": ', text)
        self.assertNotIn("raw", text)
        self.assertEqual(json.loads(text)["connection_status"], "error")

    def test_other_paths_404(self):
        for path in ("/favicon.ico", "/?x=1", "/classic/", "/classic?x=1", "/api/state/", "/api/state?x=1"):
            status, headers, body = self.request("GET", path)
            self.assertEqual(status, 404, path)
            self.assertEqual(headers["Content-Type"], "text/plain; charset=utf-8")
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assertEqual(body, b"Not found")

    def test_post_not_implemented(self):
        self.assertEqual(self.request("POST", "/api/state")[0], 501)


class PayloadTests(unittest.TestCase):
    def test_no_raw_anywhere_with_all_sources(self):
        payload = snapshot_payload(_full_model(), tide_sensor_depth=4.27)
        text = json.dumps(payload, separators=(",", ":"))
        self.assertNotIn("raw", text)
        self.assertEqual(payload["tide_sensor_depth"], 4.27)
        self.assertEqual(set(payload), {"connection_status", "data_age_seconds", "last_update_time",
                                        "weather", "wave_tide", "current", "motion",
                                        "tide_sensor_depth", "parameter_definitions"})

    def test_weather_formats(self):
        model = SharedInputModel()
        self.assertIsNone(snapshot_payload(model)["weather"])
        self.assertIsNone(snapshot_payload(model)["last_update_time"])
        model.publish_weather(_weather(datetime(2026, 11, 2, 9, 5, 7)))
        payload = snapshot_payload(model)
        self.assertEqual(payload["weather"]["observed_time"], "09:05:07 02-Nov-2026")
        self.assertRegex(payload["last_update_time"], r"^\d\d:\d\d:\d\d UTC$")
        self.assertEqual(payload["connection_status"], "not_started")

    def test_parameter_definitions(self):
        defs = snapshot_payload(SharedInputModel())["parameter_definitions"]
        self.assertEqual(defs["wave"][0], {"label": "Mean Water Level (h)", "aliases": ["WaterLevel", "h"]})
        self.assertEqual(defs["current"][0]["aliases"], ["SensorHeading", "Dir", "D"])
        self.assertEqual(defs["tide"][-1]["label"], "Turbidity Standard Deviation (Od)")
        self.assertEqual([len(defs[k]) for k in ("wave", "current", "tide")], [11, 5, 8])

    def test_wave_tide_block(self):
        wt = json.loads(json.dumps(snapshot_payload(_full_model())))["wave_tide"]
        self.assertEqual(wt["status"], "connected")
        self.assertEqual(wt["last_update_time"], "10:22:00 UTC")
        self.assertEqual((len(wt["wave_history"]), len(wt["tide_history"])), (1, 1))
        wave = wt["latest_wave"]
        self.assertEqual((wave["kind"], wave["source_format"]), ("wave", "MidasDWR"))
        self.assertEqual(wave["received_at"], "2026-11-02T10:22:00+00:00")
        names = [f["name"] for f in wave["fields"]]
        self.assertLess(names.index("SigWaveHeight"), names.index("Hs"))
        hs = wave["fields"][names.index("Hs")]
        self.assertEqual(set(hs), {"name", "value", "unit", "display_unit"})
        self.assertEqual(hs["display_unit"], "dbar")

    def test_tide_record_current_vector(self):
        tide = _svf_records()[0]
        rec = _wave_tide_record_payload(tide)
        self.assertEqual(rec["kind"], "tide")
        self.assertIsNotNone(rec["current_vector"])
        self.assertEqual(set(rec["current_vector"]), {"speed", "direction"})
        self.assertTrue(0 <= rec["current_vector"]["direction"] < 360)
        self.assertIsNone(_wave_tide_record_payload(_svf_records()[1])["current_vector"])

    def test_current_block(self):
        model = SharedInputModel()
        cur = snapshot_payload(model)["current"]
        self.assertEqual(cur, {"status": "not_started", "error": None, "age_seconds": None,
                               "last_update_time": None, "history": [], "latest": None})
        _publish_current(model, AT)
        _publish_current(model, AT + timedelta(seconds=60))
        cur = json.loads(json.dumps(_current_payload(model.snapshot().current)))
        self.assertEqual(cur["last_update_time"], "10:23:00 UTC")
        self.assertEqual(len(cur["history"]), 2)
        row = cur["history"][0]
        self.assertEqual(row[0], AT.timestamp())
        # deepest (bin 29), middle (bin 15), surface (bin 1): speed, dir pairs
        for got, want in zip(row[1:], (0.7076, 0.8, 0.2702, 109.7, 0.4082, 125.5)):
            self.assertAlmostEqual(got, want, delta=1e-4)
        latest = cur["latest"]
        self.assertEqual(latest["data_format"], "AWAC")
        self.assertEqual(latest["record_time"], "21:03:24 03-Nov-2026")
        self.assertEqual(latest["received_at"], "2026-11-02T10:23:00+00:00")
        self.assertEqual(latest["grid"][0], ["11m", "0.4kts", "126°"])
        self.assertEqual(latest["grid"][-1], ["67m", "0.7kts", "001°"])
        self.assertEqual(len(latest["grid"]), 15)
        self.assertEqual(len(latest["bins"]), 30)
        self.assertEqual(set(latest["bins"][0]), {"depth", "speed_kts", "dir_deg"})
        self.assertAlmostEqual(latest["bins"][0]["depth"], 10.8, delta=1e-9)
        self.assertEqual(set(latest["rose"]), {"deepest", "middle", "surface"})
        self.assertAlmostEqual(latest["rose"]["deepest"]["depth"], 66.8, delta=1e-9)
        self.assertAlmostEqual(latest["rose"]["middle"]["direction"], 109.7, delta=1e-9)
        self.assertAlmostEqual(latest["rose"]["surface"]["speed"], 0.4082, delta=1e-4)
        self.assertIsInstance(latest["temperature"], float)

    def test_motion_block(self):
        model = _full_model()
        motion = snapshot_payload(model, motion_freshness_seconds=1e9)["motion"]
        self.assertEqual(motion["freshness_threshold_seconds"], 1e9)
        self.assertFalse(motion["stale"])
        self.assertEqual(motion["latest"]["roll"], 1.41)
        self.assertTrue(snapshot_payload(model)["motion"]["stale"])


class AgeTests(unittest.TestCase):
    def test_age_seconds(self):
        now = datetime(2026, 1, 1, 12, 0, 10, tzinfo=timezone.utc)
        self.assertIsNone(_age_seconds(None, now))
        self.assertEqual(_age_seconds(datetime(2026, 1, 1, 12, 0, 0), now), 10.0)
        self.assertEqual(_age_seconds(datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc), now), 10.0)
        self.assertEqual(_age_seconds(datetime(2026, 1, 1, 13, 0, 0, tzinfo=timezone(timedelta(hours=1))), now), 10.0)
        self.assertEqual(_age_seconds(now + timedelta(seconds=5), now), 0.0)
        self.assertLess(_age_seconds(datetime.now(timezone.utc)), 2)


class ServerLifecycleTests(unittest.TestCase):
    def test_wildcard_address_shown_as_localhost(self):
        # Mocked server: tests never bind anything but 127.0.0.1.
        for bind in ("0.0.0.0", "::"):
            with mock.patch("web_dashboard.ThreadingHTTPServer") as server:
                server.return_value.server_address = (bind, 8501)
                self.assertEqual(LocalWebDashboard(SharedInputModel(), bind, 8501).address,
                                 "http://localhost:8501")

    def test_thread_and_fast_stop(self):
        dashboard = LocalWebDashboard(SharedInputModel(), "127.0.0.1", 0)
        self.assertRegex(dashboard.address, r"^http://127\.0\.0\.1:\d+$")
        self.assertEqual(dashboard._thread.name, "metrtgen2-web-dashboard")
        self.assertTrue(dashboard._thread.daemon)
        dashboard.start()
        start = time.monotonic()
        dashboard.stop()
        self.assertLess(time.monotonic() - start, 2.5)
        self.assertFalse(dashboard._thread.is_alive())
        dashboard.stop()  # second stop returns at once
        self.assertLess(time.monotonic() - start, 2.5)


if __name__ == "__main__":
    unittest.main()
