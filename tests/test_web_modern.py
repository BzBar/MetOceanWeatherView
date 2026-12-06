"""Modern web shell: routes, /api/modern, demo INI, desktop button (PHASE3_DESIGN §1, §2, §5; T22)."""
import http.client
import json
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from PySide6.QtWidgets import QApplication, QPushButton

import pyside_dashboard
from config import load_settings
from motion_fixtures import GOLDEN_40, golden_times
from motion import parse_tss1_line
from pyside_dashboard import OperatorMainWindow
from shared_model import SharedInputModel
from test_pyside_dashboard import FakeRuntime, window_settings
from weather_snapshot import WeatherSnapshot
from web_dashboard import WEB_DASHBOARD_HTML, LocalWebDashboard
from web_modern import MODERN_HTML

APP = QApplication.instance() or QApplication([])
ROOT = Path(__file__).resolve().parents[1]
FRESHNESS = {"met": 15.0, "wave_tide": 1800.0, "current": 900.0, "motion": 60.0}


def _model(weather_age):
    model = SharedInputModel()
    model.publish_weather(WeatherSnapshot(
        observed_at=datetime.now(timezone.utc) - timedelta(seconds=weather_age), version=1,
        wind_speed_1=8.8, wind_direction_1=255.8, wind_gust_1=7.7, wind_speed_2=6.0,
        wind_direction_2=236.0, wind_gust_2=5.8, temperature=29.5, humidity=67.0, pressure=1006.0,
        rainfall=0.0, raw_message="raw"))
    return model


class ModernRoutes(unittest.TestCase):
    def serve(self, model, **kwargs):
        dashboard = LocalWebDashboard(model, "127.0.0.1", 0, **kwargs)
        dashboard.start()
        self.addCleanup(dashboard.stop)
        self.host, self.port = dashboard.address.removeprefix("http://").rsplit(":", 1)

    def get(self, path):
        conn = http.client.HTTPConnection(self.host, int(self.port), timeout=5)
        try:
            conn.request("GET", path)
            r = conn.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            conn.close()

    def test_root_modern_classic_unchanged(self):
        self.serve(SharedInputModel())
        status, headers, body = self.get("/")
        self.assertEqual((status, headers["Cache-Control"], headers["Content-Type"]),
                         (200, "no-store", "text/html; charset=utf-8"))
        self.assertEqual(body.decode("utf-8"), MODERN_HTML)
        status, _, body = self.get("/classic")
        self.assertEqual((status, body.decode("utf-8")), (200, WEB_DASHBOARD_HTML))

    def test_state_has_no_modern_keys(self):
        self.serve(_model(0))
        state = json.loads(self.get("/api/state")[2])
        self.assertNotIn("location_name", state)
        self.assertNotIn("stale", state)

    def test_modern_payload(self):
        self.serve(_model(0), location_name="[AMOL] TEST", freshness_seconds=FRESHNESS)
        status, headers, body = self.get("/api/modern")
        self.assertEqual((status, headers["Content-Type"], headers["Cache-Control"]),
                         (200, "application/json; charset=utf-8", "no-store"))
        payload = json.loads(body)
        state = json.loads(self.get("/api/state")[2])
        for key, value in state.items():
            if key not in ("data_age_seconds", "motion"):
                self.assertEqual(payload[key], value, key)
        self.assertEqual(payload["location_name"], "[AMOL] TEST")
        self.assertEqual(payload["freshness_seconds"], FRESHNESS)
        self.assertEqual(set(payload["stale"]), set(FRESHNESS))
        self.assertNotIn("raw", body.decode("utf-8"))

    def test_stale_flags_per_source_from_config(self):
        # weather published just now: stale only for a tiny threshold; absent sources are stale.
        model = _model(0)
        time.sleep(0.05)
        self.serve(model, freshness_seconds={**FRESHNESS, "met": 0.01})
        self.assertEqual(json.loads(self.get("/api/modern")[2])["stale"],
                         {"met": True, "wave_tide": True, "current": True, "motion": True})
        self.serve(model, freshness_seconds=FRESHNESS)
        self.assertFalse(json.loads(self.get("/api/modern")[2])["stale"]["met"])

    def test_motion_stale_uses_motion_threshold(self):
        model = _model(0)
        for line, at in list(zip(GOLDEN_40, golden_times()))[1:4]:
            model.publish_motion(parse_tss1_line(line, at))
        self.serve(model, freshness_seconds=FRESHNESS)
        # fixtures are old, so motion is stale; the threshold echoed is the configured one
        payload = json.loads(self.get("/api/modern")[2])
        self.assertTrue(payload["stale"]["motion"])
        self.assertEqual(payload["freshness_seconds"]["motion"], 60.0)

    def test_404s(self):
        self.serve(SharedInputModel())
        for path in ("/classic/", "/classic?x=1", "/api/modern/", "/api/modern?x=1", "/index.html"):
            with self.subTest(path=path):
                status, _, body = self.get(path)
                self.assertEqual((status, body), (404, b"Not found"))


class ModernPage(unittest.TestCase):
    def test_shell_structure(self):
        self.assertEqual(re.findall(r'data-tab="(\w+)"[^>]*>([^<]+)<', MODERN_HTML),
                         [("overview", "Overview"), ("weather", "Weather"), ("waves", "Waves &amp; Tide"),
                          ("current", "Current"), ("motion", "Motion")])
        self.assertEqual(re.findall(r'<main id="(\w+)"', MODERN_HTML),
                         ["overview", "weather", "waves", "current", "motion"])
        for s in ('href="/classic"', "MetOcean Overview", "localStorage", "location.hash",
                  "fetch('/api/modern'", "setInterval", "--bg", 'id="theme-toggle"', 'id="sources-chip"',
                  'id="clock"'):
            with self.subTest(s=s):
                self.assertIn(s, MODERN_HTML)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_script_syntax(self):
        scripts = re.findall(r"<script>(.*?)</script>", MODERN_HTML, re.S)
        self.assertEqual(len(scripts), 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "modern.js"
            path.write_text(scripts[0], encoding="utf-8")
            result = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


class DemoIni(unittest.TestCase):
    def test_loads_with_all_sensors(self):
        settings = load_settings(ROOT / "config" / "metrtgen2_demo.ini")
        by_name = {s.section: s for s in settings.sensors}
        tide = by_name["TideWave_Source"]
        self.assertEqual((tide.source_type, tide.file.replay_interval_ms), ("file", 3000.0))
        self.assertEqual(Path(tide.file.path).name, "MidasDWR_261102102133_SVF.txt")
        self.assertEqual(by_name["Met_Source"].freshness_threshold_seconds, 15.0)
        self.assertEqual(by_name["Current_Source"].source_type, "file")
        self.assertEqual(by_name["Motion_Source"].source_type, "file")
        self.assertIn("demo", (ROOT / "config" / "metrtgen2_demo.ini").read_text().splitlines()[0].lower())


class DesktopButton(unittest.TestCase):
    def test_open_web_dashboard_button(self):
        web = mock.Mock(address="http://localhost:8501")
        window = OperatorMainWindow(window_settings(), FakeRuntime([]), web)
        window._timer.stop()
        buttons = [b for b in window.findChildren(QPushButton) if b.text() == "Open web dashboard"]
        self.assertEqual(len(buttons), 1)
        with mock.patch.object(pyside_dashboard.QDesktopServices, "openUrl") as open_url:
            buttons[0].click()
        self.assertEqual(open_url.call_args.args[0].toString(), "http://localhost:8501")


if __name__ == "__main__":
    unittest.main()
