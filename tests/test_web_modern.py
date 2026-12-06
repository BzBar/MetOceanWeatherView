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
from test_web_page import _current_motion_model, _node_run, _svf_model
from web_dashboard import WEB_DASHBOARD_HTML, LocalWebDashboard, modern_payload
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


_OVERVIEW_STUB = """
const els={};
const document={getElementById:id=>(els[id]=els[id]||{innerHTML:'',textContent:'',className:'',style:{},dataset:{}}),
  querySelectorAll:()=>[],documentElement:{dataset:{}}};
const localStorage={getItem:()=>null,setItem:()=>{}};
const location={hash:''};
const window={addEventListener:()=>{}};
let fetch=()=>new Promise(()=>{});
const setInterval=()=>0;
"""
_LIMITS = {"overall": "red", "items": [
    {"key": "WindSpeedLimit", "label": "Wind", "unit": "kts", "value": 28.0, "limit": 35.0, "status": "amber"},
    {"key": "HsLimit", "label": "Hs", "unit": "m", "value": 1.6, "limit": 1.5, "status": "red"},
    {"key": "RollLimit", "label": "Roll", "unit": "deg", "value": 0.5, "limit": 3.0, "status": "green"},
    {"key": "HeaveLimit", "label": "Heave", "unit": "m", "value": None, "limit": 2.0, "status": "unknown"}]}
_MOTION = {"latest": {"pitch": -0.41, "roll": 1.42, "heave": 0.1}, "age_seconds": 1.0,
           "cap437": {"roll_max": 1.5, "pitch_max": 0.5, "max_heave": 0.2}}
_HIST = {"window_s": 10800, "weather": [[1000.0 + 600 * i, 8.0 + i, 5.0, 9.0, 7.0, 0, 0, 1010, 29, 60]
                                        for i in range(19)],
         "wave": [[1000.0 + 600 * i, 0.5, 1.0, 5.0] for i in range(19)]}


def snapshot_weather():
    return modern_payload(_model(0), None, "", FRESHNESS)["weather"]


def _tab(call, state_patch=None, drop=(), **js_vars):
    state = modern_payload(_svf_model(), 4.27, "[AMOL] DEMO", FRESHNESS)
    state.update({"weather": snapshot_weather(), "limits": _LIMITS, "motion": _MOTION, "stale": {k: False for k in FRESHNESS},
                  "current": {"age_seconds": 2.0, "latest": {"rose": {"surface": {
                      "depth": 1, "speed": 0.25, "direction": 90.0}}}},
                  "wave_tide": {**state["wave_tide"], "age_seconds": 3.0},
                  "pressure_tendency": {"state": "falling", "delta_hpa": -3.4, "rapid_fall": True}})
    state.update(state_patch or {})
    for k in drop:
        state[k] = None
    assigns = "".join(f"{k}={json.dumps(v)};" for k, v in js_vars.items())
    script = re.findall(r"<script>(.*?)</script>", MODERN_HTML, re.S)[0]
    out = _node_run(_OVERVIEW_STUB + script + f"""
state={json.dumps(state)};{assigns}{call};
console.log(JSON.stringify(els));""")
    return json.loads(out)


def _overview(state_patch=None, hist=_HIST, drop=()):
    return _tab("renderOverview()", state_patch, drop, hist=hist)


class OverviewRender(unittest.TestCase):
    def test_dom_ids_and_no_external_urls(self):
        for i in ("limits-strip", "card-wind", "card-sea", "card-weather", "card-motion", "card-current",
                  "trend-wind", "trend-sea", "health", "range-toggle"):
            self.assertIn(f'id="{i}"', MODERN_HTML)
        self.assertNotRegex(MODERN_HTML, r"https?://|//cdn|@import")

    def test_full_render(self):
        e = _overview()
        self.assertEqual(e["title"]["textContent"], "MetOcean Overview \u00b7 [AMOL] DEMO")
        self.assertEqual(e["sources-chip"]["textContent"], "4/4 sources live")
        strip = e["limits-strip"]["innerHTML"]
        self.assertIn("badge s-red", strip)
        for cls, text in (("s-amber", "Wind 28/35 kts"), ("s-red", "Hs 1.6/1.5 m"),
                          ("s-green", "Roll 0.5/3 deg"), ("s-unknown", "Heave \u2014/2 m")):
            self.assertRegex(strip, rf'chip {cls}">{re.escape(text)}')
        self.assertEqual(e["card-wind"]["innerHTML"].count('class="tag">REL'), 2)
        self.assertIn("8.8", e["card-wind"]["innerHTML"])
        self.assertIn("s-red", e["card-sea"]["innerHTML"])
        self.assertIn("rapid fall", e["card-weather"]["innerHTML"])
        self.assertIn("s-amber", e["card-weather"]["innerHTML"])
        self.assertIn("CAP 437 max", e["card-motion"]["innerHTML"])
        self.assertIn("0.25", e["card-current"]["innerHTML"])
        self.assertEqual(e["card-wind"]["className"], "card")
        self.assertIn("stroke-dasharray", e["trend-wind"]["innerHTML"])
        self.assertIn("<path", e["trend-sea"]["innerHTML"])
        self.assertEqual(e["health"]["innerHTML"].count("LIVE"), 4)

    def test_no_limits_hides_strip(self):
        e = _overview({"limits": None})
        self.assertEqual(e["limits-strip"]["innerHTML"], "")
        self.assertNotIn("stroke-dasharray", e["trend-wind"]["innerHTML"])

    def test_stale_source_greyed(self):
        e = _overview({"stale": {**{k: False for k in FRESHNESS}, "wave_tide": True},
                       "wave_tide": {"age_seconds": 42.0, "latest_wave": None, "latest_tide": None}})
        self.assertEqual(e["card-sea"]["className"], "card stale")
        self.assertIn("STALE \u00b7 42 s", e["card-sea"]["innerHTML"])
        self.assertEqual(e["card-wind"]["className"], "card")
        self.assertEqual(e["sources-chip"]["textContent"], "3/4 sources live")
        self.assertIn("Wave/Tide: STALE \u00b7 42 s", e["health"]["innerHTML"])

    def test_missing_data_shows_dash(self):
        e = _overview({"limits": None}, drop=("wave_tide", "current", "motion", "weather"))
        for card in ("card-wind", "card-sea", "card-weather", "card-motion", "card-current"):
            html = e[card]["innerHTML"]
            self.assertIn("\u2014", html, card)
            for bad in ("NaN", "undefined", "null"):
                self.assertNotIn(bad, html, card)

    def test_empty_or_missing_history(self):
        for hist in ({"window_s": 10800, "weather": [], "wave": []}, None):
            e = _overview(hist=hist)
            self.assertIn("No history yet", e["trend-wind"]["innerHTML"])
            self.assertIn("No history yet", e["trend-sea"]["innerHTML"])

    def test_no_state_renders(self):
        script = re.findall(r"<script>(.*?)</script>", MODERN_HTML, re.S)[0]
        out = json.loads(_node_run(_OVERVIEW_STUB + script + "\nstate=null;hist=null;renderOverview();console.log(JSON.stringify(els));"))
        self.assertEqual(out["sources-chip"]["textContent"], "0/4 sources live")
        self.assertIn("NO DATA", out["health"]["innerHTML"])

    def test_light_theme_uses_variables_only(self):
        self.assertIn(':root[data-theme="light"]', MODERN_HTML)
        self.assertNotRegex(re.findall(r"<style>(.*?)</style>", MODERN_HTML, re.S)[0].split(":root[data-theme")[1], r"#0b1220")


_HIST24 = {"window_s": 86400, "weather": [[1000.0 + 600 * i, 8.0 + i % 5, 6.0, 9.0, 7.0, (i * 25) % 360, 200.0, 1008 + i % 3, 29 + i % 2, 60 + i % 4]
                                          for i in range(144)]}
WEATHER_IDS = ("w-wind", "w-rose1", "w-rose2", "w-trend-wind", "w-trend-pressure", "w-trend-temp", "w-trend-hum", "w-rain")


class WeatherRender(unittest.TestCase):
    def run_weather(self, patch=None, hist24=_HIST24, drop=()):
        return _tab("renderWeather()", patch, drop, hist24=hist24)

    def test_dom_ids(self):
        for i in WEATHER_IDS:
            self.assertIn(f'id="{i}"', MODERN_HTML)

    def test_full_render(self):
        e = self.run_weather()
        for i in WEATHER_IDS:
            self.assertTrue(e[i]["className"].startswith("tile"), i)
        self.assertEqual(e["w-wind"]["innerHTML"].count('class="tag">REL'), 2)
        self.assertIn("A1 \u2212 A2", e["w-wind"]["innerHTML"])
        self.assertIn("Wind max 28.0/35 kts", e["w-wind"]["innerHTML"])
        self.assertIn("s-amber", e["w-wind"]["innerHTML"])
        for i in ("w-rose1", "w-rose2"):
            self.assertIn("REL", e[i]["innerHTML"]); self.assertIn("n=144", e[i]["innerHTML"])
        self.assertIn("stroke-dasharray", e["w-trend-wind"]["innerHTML"])
        for i in ("w-trend-wind", "w-trend-pressure", "w-trend-temp", "w-trend-hum"):
            self.assertIn("<path", e[i]["innerHTML"], i)
        self.assertIn("rapid fall", e["w-trend-pressure"]["innerHTML"])
        self.assertNotRegex(json.dumps(e), r"NaN|undefined|null")

    def test_stale_greyed(self):
        e = self.run_weather({"stale": {**{k: False for k in FRESHNESS}, "met": True}, "data_age_seconds": 30.0})
        for i in WEATHER_IDS:
            self.assertEqual(e[i]["className"], e[i]["className"].split(" stale")[0] + " stale", i)
        self.assertIn("STALE \u00b7 30 s", e["w-wind"]["innerHTML"])

    def test_missing_shows_dash(self):
        e = self.run_weather({"limits": None}, drop=("weather",))
        for i in ("w-wind", "w-trend-pressure", "w-trend-temp", "w-trend-hum", "w-rain"):
            self.assertIn("\u2014", e[i]["innerHTML"], i)
        self.assertNotRegex(json.dumps(e), r"NaN|undefined|null")

    def test_empty_or_missing_history(self):
        for hist in ({"window_s": 86400, "weather": []}, None):
            e = self.run_weather(hist24=hist)
            for i in ("w-rose1", "w-rose2", "w-trend-wind", "w-trend-pressure", "w-trend-temp", "w-trend-hum"):
                self.assertIn("No history yet", e[i]["innerHTML"], i)
            self.assertNotRegex(json.dumps(e), r"NaN|undefined")


WAVES_IDS = ("v-now", "v-trend-h", "v-trend-period", "v-trend-dir", "v-tide-level", "v-tide-temp", "v-tide-cond")


class WavesRender(unittest.TestCase):
    def run_waves(self, patch=None, drop=()):
        return _tab("renderWaves()", patch, drop)

    def test_dom_ids(self):
        for i in WAVES_IDS:
            self.assertIn(f'id="{i}"', MODERN_HTML)

    def test_full_render(self):
        e = self.run_waves()
        for i in WAVES_IDS:
            self.assertEqual(e[i]["className"].split()[0], "tile", i)
        self.assertIn("<circle", e["v-trend-dir"]["innerHTML"])
        for i in ("v-trend-h", "v-trend-period", "v-tide-level", "v-tide-temp"):
            self.assertIn("<path", e[i]["innerHTML"], i)
        self.assertIn("No history yet", e["v-tide-cond"]["innerHTML"])  # SVF fixture has no conductivity
        self.assertIn("s-red", e["v-now"]["innerHTML"])  # Hs limit red in fixture
        self.assertIn("Hs 1.6/1.5 m", e["v-now"]["innerHTML"])
        self.assertIn("stroke-dasharray", e["v-trend-h"]["innerHTML"])
        self.assertIn("Peak dir", e["v-now"]["innerHTML"])
        self.assertNotRegex(json.dumps(e), r"NaN|undefined|null")

    def test_stale_greyed(self):
        e = self.run_waves({"stale": {**{k: False for k in FRESHNESS}, "wave_tide": True}})
        for i in WAVES_IDS:
            self.assertTrue(e[i]["className"].endswith(" stale"), i)
        self.assertIn("STALE", e["v-now"]["innerHTML"])

    def test_missing_shows_dash(self):
        e = self.run_waves({"limits": None}, drop=("wave_tide",))
        self.assertIn("\u2014", e["v-now"]["innerHTML"])
        for i in WAVES_IDS[1:]:
            self.assertIn("No history yet", e[i]["innerHTML"], i)
        self.assertNotRegex(json.dumps(e), r"NaN|undefined|null")

    def test_empty_history(self):
        wt = {"age_seconds": 3.0, "latest_wave": None, "latest_tide": None, "wave_history": [], "tide_history": []}
        e = self.run_waves({"wave_tide": wt})
        for i in WAVES_IDS[1:]:
            self.assertIn("No history yet", e[i]["innerHTML"], i)

    def test_no_tide_sensor_depth_no_level_curve(self):
        e = self.run_waves({"tide_sensor_depth": None})
        self.assertIn("No history yet", e["v-tide-level"]["innerHTML"])
        self.assertIn("<path", e["v-tide-temp"]["innerHTML"])


CURRENT_IDS = ("c-levels", "c-profile", "c-arrows", "c-trend")
_CURLIM = {"overall": "amber", "items": [{"key": "CurrentSpeedLimit", "label": "Current", "unit": "kts", "value": 1.3,
                                           "limit": 1.5, "status": "amber"}]}


class CurrentRender(unittest.TestCase):
    def run_current(self, patch=None, drop=()):
        real = modern_payload(_current_motion_model(), None, "", FRESHNESS)["current"]
        return _tab("renderCurrent()", {"current": real, "limits": _CURLIM, **(patch or {})}, drop)

    def test_dom_ids(self):
        for i in CURRENT_IDS:
            self.assertIn(f'id="{i}"', MODERN_HTML)

    def test_full_render(self):
        e = self.run_current()
        for i in CURRENT_IDS:
            self.assertEqual(e[i]["className"], "tile s" + ("6" if i == "c-trend" else "2"), i)
        self.assertEqual(e["c-levels"]["innerHTML"].count("<svg"), 3)
        self.assertIn("s-amber", e["c-levels"]["innerHTML"])
        self.assertIn("Surface 1.3/1.5 kts", e["c-levels"]["innerHTML"])
        # 30 bins: one arrow per bin; surface, mid, deep highlighted in the profile
        self.assertEqual(e["c-arrows"]["innerHTML"].count("rotate("), 30)
        for name in ("Surface", "Mid", "Deep"):
            self.assertIn(f">{name}</text>", e["c-profile"]["innerHTML"])
        self.assertEqual(e["c-profile"]["innerHTML"].count('r="7"'), 3)
        self.assertIn("stroke-dasharray", e["c-profile"]["innerHTML"])
        self.assertIn("<path", e["c-trend"]["innerHTML"])
        self.assertIn("stroke-dasharray", e["c-trend"]["innerHTML"])
        self.assertNotRegex(json.dumps(e), r"NaN|undefined|null")

    def test_stale_greyed(self):
        e = self.run_current({"stale": {**{k: False for k in FRESHNESS}, "current": True}})
        for i in CURRENT_IDS:
            self.assertTrue(e[i]["className"].endswith(" stale"), i)
        self.assertIn("STALE", e["c-levels"]["innerHTML"])

    def test_missing_shows_dash(self):
        e = self.run_current({"limits": None}, drop=("current",))
        self.assertIn("\u2014", e["c-levels"]["innerHTML"])
        for i in ("c-profile", "c-arrows"):
            self.assertIn("No data", e[i]["innerHTML"], i)
        self.assertIn("No history yet", e["c-trend"]["innerHTML"])
        self.assertNotRegex(json.dumps(e), r"NaN|undefined|null")

    def test_empty_history(self):
        cur = modern_payload(_current_motion_model(), None, "", FRESHNESS)["current"]
        e = self.run_current({"current": {**cur, "history": []}})
        self.assertIn("No history yet", e["c-trend"]["innerHTML"])
        self.assertIn("<circle", e["c-profile"]["innerHTML"])


MOTION_IDS = ("m-now", "m-dials", "m-cap", "m-trend-incl", "m-trend-heave", "m-stats")
_MOTLIM = {"overall": "red", "items": [
    {"key": "PitchLimit", "label": "Pitch", "unit": "deg", "value": 3.5, "limit": 3.0, "status": "red"},
    {"key": "RollLimit", "label": "Roll", "unit": "deg", "value": 1.0, "limit": 3.0, "status": "green"},
    {"key": "HeaveLimit", "label": "Heave", "unit": "m", "value": 1.7, "limit": 2.0, "status": "amber"}]}


class MotionRender(unittest.TestCase):
    def run_motion(self, patch=None, drop=(), motion=None):
        real = modern_payload(_current_motion_model(), None, "", FRESHNESS)["motion"]
        return _tab("renderMotion()", {"motion": motion or real, "limits": _MOTLIM, **(patch or {})}, drop)

    def test_dom_ids(self):
        for i in MOTION_IDS:
            self.assertIn(f'id="{i}"', MODERN_HTML)

    def test_full_render(self):
        e = self.run_motion()
        for i in MOTION_IDS:
            self.assertTrue(e[i]["className"].startswith("tile s"), i)
        now = e["m-now"]["innerHTML"]
        self.assertIn("s-red", now); self.assertIn("s-amber", now)
        self.assertRegex(now, r"SETTLED|NOT SETTLED")
        self.assertIn("Pitch 3.5/3 deg", now)
        self.assertEqual(e["m-dials"]["innerHTML"].count("<svg"), 2)
        self.assertEqual(e["m-dials"]["innerHTML"].count('stroke="var(--red)"'), 4)  # two red sectors per dial
        self.assertIn("CAP 437 MAXIMA", e["m-cap"]["innerHTML"])
        self.assertIn("Roll max", e["m-cap"]["innerHTML"])
        for i in ("m-trend-incl", "m-trend-heave"):
            self.assertIn("<path", e[i]["innerHTML"], i)
            self.assertIn('fill="var(--red)" opacity=".15"', e[i]["innerHTML"], i)
        self.assertIn("Window (", e["m-stats"]["innerHTML"])
        self.assertIn("Last minute (", e["m-stats"]["innerHTML"])
        self.assertNotRegex(json.dumps(e), r"NaN|undefined|null|Infinity")

    def test_no_limits_no_bands_or_sectors(self):
        e = self.run_motion({"limits": None})
        self.assertNotIn("opacity", e["m-trend-incl"]["innerHTML"])
        self.assertNotIn("var(--red)", e["m-dials"]["innerHTML"])

    def test_stale_greyed(self):
        e = self.run_motion({"stale": {**{k: False for k in FRESHNESS}, "motion": True}})
        for i in MOTION_IDS:
            self.assertTrue(e[i]["className"].endswith(" stale"), i)
        self.assertIn("STALE", e["m-now"]["innerHTML"])

    def test_missing_shows_dash(self):
        e = _tab("renderMotion()", {"limits": None}, drop=("motion",))
        self.assertIn("\u2014", e["m-now"]["innerHTML"])
        self.assertIn("SETTLED \u2014", e["m-now"]["innerHTML"])
        self.assertIn("CAP 437 \u2014", e["m-cap"]["innerHTML"])
        self.assertIn("No history yet", e["m-trend-incl"]["innerHTML"])
        self.assertIn("\u2014", e["m-stats"]["innerHTML"])
        self.assertNotRegex(json.dumps(e), r"NaN|undefined|null")

    def test_empty_history(self):
        real = modern_payload(_current_motion_model(), None, "", FRESHNESS)["motion"]
        e = self.run_motion(motion={**real, "history": []})
        for i in ("m-trend-incl", "m-trend-heave"):
            self.assertIn("No history yet", e[i]["innerHTML"], i)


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
