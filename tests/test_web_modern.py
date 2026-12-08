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

    def test_display_current_slice_seconds(self):
        self.serve(_model(0))
        self.assertEqual(json.loads(self.get("/api/modern")[2])["display"], {"current_slice_seconds": 10.0})
        self.serve(_model(0), current_slice_seconds=4.0)
        self.assertEqual(json.loads(self.get("/api/modern")[2])["display"], {"current_slice_seconds": 4.0})

    def test_main_passes_slice_seconds(self):
        settings = load_settings(ROOT / "config" / "metrtgen2_demo.ini")
        with mock.patch("pyside_dashboard.AcquisitionRuntime"), mock.patch("pyside_dashboard.OperatorMainWindow"), \
                mock.patch("pyside_dashboard.QApplication"), mock.patch("pyside_dashboard.LocalWebDashboard") as web, \
                mock.patch("pyside_dashboard.load_settings", return_value=settings), self.assertRaises(SystemExit):
            pyside_dashboard.main("x.ini")
        self.assertEqual(web.call_args.kwargs["current_slice_seconds"], settings.operational_display.current_slice_seconds)

    def test_main_seeds_only_when_configured(self):
        for ini, calls in (("metrtgen2_demo.ini", 1), ("metrtgen2.ini", 0)):
            settings = load_settings(ROOT / "config" / ini)
            with mock.patch("pyside_dashboard.AcquisitionRuntime"), mock.patch("pyside_dashboard.OperatorMainWindow"), \
                    mock.patch("pyside_dashboard.QApplication"), mock.patch("pyside_dashboard.LocalWebDashboard"), \
                    mock.patch("pyside_dashboard.seed_demo_history") as seed, \
                    mock.patch("pyside_dashboard.load_settings", return_value=settings), self.assertRaises(SystemExit):
                pyside_dashboard.main("x.ini")
            self.assertEqual(seed.call_count, calls, ini)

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


    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_embed_mode_forces_overview_and_hides_nav(self):
        self.assertIn("body.embed header,body.embed nav{display:none}", MODERN_HTML)
        script = re.findall(r"<script>(.*?)</script>", MODERN_HTML, re.S)[0]
        for hash_, embedded, shown in (("#embed", True, "overview"), ("#embed-weather", True, "weather"),
                                       ("#embed-waves", True, "waves"), ("#embed-current", True, "current"), ("#embed-bogus", True, "overview"),
                                       ("#weather", False, "weather")):
            with self.subTest(hash=hash_):
                stub = _OVERVIEW_STUB.replace("const location={hash:''};", f"const location={{hash:'{hash_}'}};")
                out = json.loads(_node_run(stub + script + """
setTab();console.log(JSON.stringify({body:document.body.classList.added,
  hidden:Object.fromEntries(TABS.map(t=>[t,els[t].hidden]))}));"""))
                self.assertEqual(out["body"], ["embed"] if embedded else [])
                self.assertEqual([t for t, h in out["hidden"].items() if not h], [shown])


_OVERVIEW_STUB = """
const els={};
const document={getElementById:id=>(els[id]=els[id]||{innerHTML:'',textContent:'',className:'',style:{},dataset:{}}),
  querySelectorAll:()=>[],documentElement:{dataset:{}},body:{classList:{added:[],add(c){this.added.push(c);}}}};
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
_HIST = {"window_s": 10800, "weather": [[1000.0 + 600 * i, 8.0 + i, 5.0, 9.0, 7.0, 0, 0, 1010, 29, 60, 0.2 * i]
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
    return _tab("renderOverview()", state_patch, drop, hist24=hist)


OV_IDS = ("limits-strip", "health", "ov-a1", "ov-a2", "ov-baro", "ov-env", "ov-wave",
          "ov-tide", "ov-cur", "t-met", "t-wave", "t-tide", "t-cur")


class OverviewRender(unittest.TestCase):
    def test_dom_ids_and_no_external_urls(self):
        for i in OV_IDS:
            self.assertIn(f'id="{i}"', MODERN_HTML)
        for gone in ("card-wind", "trend-sea", "range-toggle"):
            self.assertNotIn(gone, MODERN_HTML)
        self.assertNotRegex(MODERN_HTML, r"https?://|//cdn|@import")

    def test_full_render(self):
        e = _overview()
        self.assertEqual(e["title"]["textContent"], "MetOcean Overview · [AMOL] DEMO")
        self.assertEqual(e["sources-chip"]["textContent"], "4/4 sources live")
        strip = e["limits-strip"]["innerHTML"]
        self.assertIn("badge s-red", strip)
        for cls, text in (("s-amber", "Wind 28/35 kts"), ("s-red", "Hs 1.6/1.5 m"),
                          ("s-green", "Roll 0.5/3 deg"), ("s-unknown", "Heave —/2 m")):
            self.assertRegex(strip, rf'chip {cls}">{re.escape(text)}')
        for i, spd in ((1, "8.8"), (2, "6.0")):
            a = e[f"ov-a{i}"]["innerHTML"]
            self.assertEqual(a.count("<svg"), 2)  # compass + speed dial
            self.assertIn("tag\">REL", a)
            self.assertIn(f"Anemometer {i}", a)
            self.assertIn("vbx", a)
            self.assertIn(spd, a)
            self.assertEqual(e[f"ov-a{i}"]["className"], "pn")
        self.assertIn("vbx s-amber", e["ov-a1"]["innerHTML"])  # WindSpeedLimit amber colours the speed box
        self.assertIn("1006.0", e["ov-baro"]["innerHTML"])
        self.assertIn("Rapid Fall", e["ov-baro"]["innerHTML"])
        self.assertRegex(e["ov-baro"]["innerHTML"], r'class="y-unit"[^>]*>hPa<')
        env = e["ov-env"]["innerHTML"]
        self.assertEqual(env.count("<svg"), 3)  # thermometer, humidity tube, rainfall bars
        for text in ("29.5", "67", "Cumulative", "mm/h"):
            self.assertIn(text, env)
        self.assertIn('class="hv s-red"', e["ov-wave"]["innerHTML"])  # Hs 1.6 > limit coloured by status
        self.assertIn("now", e["ov-tide"]["innerHTML"])
        self.assertIn("stroke-dasharray", e["ov-wave"]["innerHTML"])  # Hs/Hmax limit lines
        self.assertIn("<path", e["ov-wave"]["innerHTML"])
        self.assertEqual(e["ov-cur"]["innerHTML"].count("<svg"), 2)  # profile + rose
        self.assertIn("0.3 kts", e["ov-cur"]["innerHTML"])  # no bins: falls back to the surface rose value
        for t, head in (("t-met", "One-Minute Meteorology Summary at"), ("t-wave", "Wave Data at"),
                        ("t-tide", "Tide / Misc Data at"), ("t-cur", "Surface Current at")):
            self.assertIn(head, e[t]["innerHTML"], t)
        met = e["t-met"]["innerHTML"]
        for s in ("Mean Wind Speed 1", "Maximum Wind Gust 2", "Mean Barometric Pressure", "Accumulated Rainfall"):
            self.assertIn(s, met)
        self.assertIn("Significant Wave Height", e["t-wave"]["innerHTML"])
        self.assertIn("Tide Above Datum", e["t-tide"]["innerHTML"])
        self.assertIn("Current Speed", e["t-cur"]["innerHTML"])
        self.assertEqual(e["health"]["innerHTML"].count("Live"), 4)

    def test_no_limits_hides_strip(self):
        e = _overview({"limits": None})
        self.assertEqual(e["limits-strip"]["innerHTML"], "")
        self.assertNotIn("stroke-dasharray", e["ov-wave"]["innerHTML"])
        self.assertNotIn(" s-amber\">8", e["ov-a1"]["innerHTML"])

    def test_stale_source_greyed(self):
        e = _overview({"stale": {**{k: False for k in FRESHNESS}, "wave_tide": True},
                       "wave_tide": {"age_seconds": 42.0, "latest_wave": None, "latest_tide": None}})
        for i in ("ov-wave", "ov-tide", "t-wave", "t-tide"):
            self.assertEqual(e[i]["className"], "pn stale" if i[0] == "o" else "pn tb stale", i)
        self.assertIn("Stale · 42 s", e["ov-wave"]["innerHTML"])
        self.assertEqual(e["ov-a1"]["className"], "pn")
        self.assertEqual(e["sources-chip"]["textContent"], "3/4 sources live")
        self.assertIn("Wave/Tide: Stale · 42 s", e["health"]["innerHTML"])

    def test_missing_data_shows_dash(self):
        e = _overview({"limits": None}, drop=("wave_tide", "current", "motion", "weather"))
        for i in OV_IDS[2:]:
            html = e[i]["innerHTML"]
            self.assertTrue(html, i)
            for bad in ("NaN", "undefined", "null"):
                self.assertNotIn(bad, html, i)
        for i in ("ov-a1", "ov-baro", "ov-env", "t-met", "t-wave", "t-tide", "t-cur"):
            self.assertIn("—", e[i]["innerHTML"], i)

    def test_empty_or_missing_history(self):
        for hist in ({"window_s": 86400, "weather": [], "wave": []}, None):
            e = _overview(hist=hist)
            self.assertIn("No History Yet", e["ov-wave"]["innerHTML"])
            self.assertIn("—", e["t-met"]["innerHTML"])
            self.assertIn("Wave Data at", e["t-wave"]["innerHTML"])

    def test_half_dial_bands_and_needles(self):
        e = _tab("els.x={innerHTML:halfDial(12,50,true)}")["x"]["innerHTML"]
        for col in ("#C9CCD1", "#F2C500", "#E5601F", "#E21836"):
            self.assertIn(f'stroke="{col}" stroke-width="14"', e)
        self.assertEqual(e.count('stroke-width="14"'), 4)
        self.assertEqual(e.count("<polygon"), 2)  # speed + gust needle
        self.assertIn(">60<", e)

    def test_rain_hourly_increase_and_reset(self):
        t1, row = 100000.0, lambda t, c: [t, 0, 0, 0, 0, 0, 0, 0, 0, 0, c]
        rows = [row(t1 - 90000, 5.0), row(t1 - 7300, 5.0), row(t1 - 3700, 5.2), row(t1 - 3000, 5.2),
                row(t1 - 100, 6.2), row(t1, 0.0)]
        out = _tab(f"els.x={{v:rainHourly({json.dumps(rows)})}}")["x"]["v"]
        expected = [0] * 24
        expected[22], expected[23] = 0.2, 1.0  # reset step (6.2 -> 0.0) counts 0; row older than 24 h is only the baseline
        self.assertEqual(len(out), 24)
        for got, want in zip(out, expected):
            self.assertAlmostEqual(got, want)
        self.assertEqual(_tab('els.x={v:rainHourly([[1,2,3]])}')["x"]["v"], [0] * 24)

    def test_wave_tide_24h_axis_newest_at_right(self):
        e = _overview()
        wave = e["ov-wave"]["innerHTML"]
        self.assertIn('cx="390.0"', wave)  # newest sample on the right edge
        self.assertIn("<path", wave)  # joined by a line
        self.assertGreater(wave.count("<circle"), 10)  # a point per record
        self.assertIn(">now<", wave)

    def test_current_steps_one_depth_every_n_seconds(self):
        bins = [{"depth": d, "speed_kts": sp, "dir_deg": dr} for d, sp, dr in ((5, 0.2, 10), (15, 0.3, 143), (25, 0.4, 200))]
        cur = {"age_seconds": 2.0, "latest": {"bins": bins, "rose": {"surface": {"depth": 5, "speed": 0.2, "direction": 10}}}}
        for ms, want in ((0, "5 m: 0.2 kts → 10°"), (10000, "15 m: 0.3 kts → 143°"), (25000, "25 m: 0.4 kts → 200°"),
                         (30000, "5 m: 0.2 kts → 10°")):
            html = _tab(f"Date.now=()=>{ms};renderOverview()", {"current": cur, "display": {"current_slice_seconds": 10}},
                        hist24=_HIST)["ov-cur"]["innerHTML"]
            self.assertIn(want, html, ms)
            self.assertIn('r="6"', html)  # highlighted profile point
        html = _tab("Date.now=()=>4000;renderOverview()", {"current": cur, "display": {"current_slice_seconds": 2}},
                    hist24=_HIST)["ov-cur"]["innerHTML"]
        self.assertIn("25 m", html)  # slice 4000/2000 = 2 -> third depth

    def test_no_state_renders(self):
        script = re.findall(r"<script>(.*?)</script>", MODERN_HTML, re.S)[0]
        out = json.loads(_node_run(_OVERVIEW_STUB + script + "\nstate=null;hist24=null;renderOverview();console.log(JSON.stringify(els));"))
        self.assertEqual(out["sources-chip"]["textContent"], "0/4 sources live")
        self.assertIn("No Data", out["health"]["innerHTML"])

    def test_brand_light_default_dark_optional(self):
        css = re.findall(r"<style>(.*?)</style>", MODERN_HTML, re.S)[0]
        root = css.split(':root[data-theme="dark"]')[0]
        for c in ("--bg:#EDEDEE", "--panel:#FFFFFF", "--text:#0B2D71"):
            self.assertIn(c, root)
        self.assertNotIn("#0b1220", root)
        self.assertIn("border-bottom:4px solid #E21836", css)  # navy header red bar
        self.assertIn("setTheme(saved==='dark'?'dark':'light')", MODERN_HTML)


_HIST24 = {"window_s": 86400, "weather": [[1000.0 + 600 * i, 8.0 + i % 5, 6.0, 9.0, 7.0, (i * 25) % 360, 200.0, 1008 + i % 3,
                                          29 + i % 2, 60 + i % 4, 0.5 * (i // 10)] for i in range(144)]}
WEATHER_IDS = ("w-a1", "w-a2", "w-r1", "w-r2", "w-ws", "w-tp", "w-tt", "w-th", "w-wind-trend")


class WeatherRender(unittest.TestCase):
    def run_weather(self, patch=None, hist24=_HIST24, drop=()):
        return _tab("renderWeather()", patch, drop, hist24=hist24)

    def test_dom_ids(self):
        for i in WEATHER_IDS:
            self.assertIn(f'id="{i}"', MODERN_HTML)
        self.assertNotIn('id="w-sum"', MODERN_HTML)

    def test_full_render(self):
        e = self.run_weather()
        for i in WEATHER_IDS:
            self.assertTrue(e[i]["className"].startswith("pn"), i)
        for i in (1, 2):
            h = e[f"w-a{i}"]["innerHTML"]
            self.assertEqual(h.count("<svg"), 2, i)  # compass + 0-60 dial, side by side
            self.assertIn("Wind Direction", h)
            self.assertIn('class="from-mark"', h)  # clear FROM pointer
            r = e[f"w-r{i}"]["innerHTML"]  # wind rose: own card, with its description
            self.assertEqual(r.count("<svg"), 1)
            self.assertIn("From</b> That Direction", r)
            self.assertLess(r.index("</svg>"), r.index('class="rdesc"'))  # description under the rose
            self.assertIn("144 Samples", r)
        self.assertIn("vbx s-amber", e["w-a1"]["innerHTML"])  # WindSpeedLimit amber in _LIMITS
        ws = e["w-ws"]["innerHTML"]
        self.assertEqual(ws.count("<svg"), 3)  # baro, thermometer, humidity tube
        self.assertIn("Rapid Fall", e["w-tp"]["innerHTML"])  # tendency in the pressure trend title
        for i in ("w-tp", "w-tt", "w-th"):
            self.assertIn("<path", e[i]["innerHTML"], i)
        self.assertIn("url(#gE5601FE21836-w)", ws)  # gradient ids unique to this tab
        self.assertNotIn("url(#gE5601FE21836)", ws)
        wt = e["w-wind-trend"]["innerHTML"]  # Wind Speed view by default: Anemometer 1 / 2
        self.assertIn("Wind Speed (kts) · 24 h", wt)
        self.assertEqual(wt.count("<path"), 2)
        self.assertIn('class="pill on" onclick="setWindSub(\'speed\')"', wt)
        self.assertIn("Anemometer 2", wt)
        self.assertIn('stroke-dasharray="6 4"', wt)  # wind speed limit line
        self.assertIn('class="lim-lbl"', wt)  # dashed limit lines are labelled
        self.assertIn("Wind Limit 35 kts", wt)  # wind keeps "Limit"; waves say "Warning"
        self.assertIn('class="y-unit"', wt)
        for i, unit in (("w-wind-trend", "kts"), ("w-tp", "hPa"), ("w-tt", "\u00b0C"), ("w-th", "%")):
            self.assertIn(f'class="y-unit" x="44"', e[i]["innerHTML"], i)
            self.assertRegex(e[i]["innerHTML"], f'class="y-unit"[^>]*>{unit}<', i)
        th = e["w-th"]["innerHTML"]  # Humidity / Rainfall share one card, Humidity by default
        self.assertIn("Humidity (%)", th)
        self.assertIn('class="pill on" onclick="setWxSub(\'hum\')"', th)
        self.assertIn('class="pill" onclick="setWxSub(\'rain\')"', th)
        self.assertNotIn('id="w-rain"', MODERN_HTML)
        r1 = e["w-r1"]["innerHTML"]  # N-S / W-E cross in the ring; short text (no "24 h", the title has it)
        self.assertIn('class="rose-cross" d="M0 -80V80M-80 0H80"', r1)
        self.assertNotIn("more often · 24 h", r1)

        self.assertNotRegex(json.dumps(e), r"NaN|undefined|null")

    def test_gust_view(self):
        wt = _tab("renderWeather()", hist24=_HIST24, windSub="gust")["w-wind-trend"]["innerHTML"]
        self.assertIn("Wind Gust (kts) · 24 h", wt)
        self.assertEqual(wt.count("<path"), 2)
        self.assertIn('class="pill on" onclick="setWindSub(\'gust\')"', wt)
        self.assertNotIn("Wind Limit", wt)  # no WindGustLimit in the fixture

    def test_rainfall_view(self):
        th = _tab("renderWeather()", hist24=_HIST24, wxSub="rain")["w-th"]["innerHTML"]
        self.assertIn("Rainfall · Cumulative", th)
        self.assertIn("Cumulative", th)
        self.assertIn("<path", th)
        self.assertIn('class="pill on" onclick="setWxSub(\'rain\')"', th)

    def test_stale_greyed(self):
        e = self.run_weather({"stale": {**{k: False for k in FRESHNESS}, "met": True}, "data_age_seconds": 30.0})
        for i in WEATHER_IDS:
            self.assertTrue(e[i]["className"].endswith(" stale"), i)
        self.assertIn("Stale \u00b7 30 s", e["w-a1"]["innerHTML"])

    def test_missing_shows_dash(self):
        e = self.run_weather({"limits": None}, drop=("weather",))
        for i in ("w-a1", "w-a2", "w-ws"):
            self.assertIn("\u2014", e[i]["innerHTML"], i)
        self.assertNotRegex(json.dumps(e), r"NaN|undefined|null")

    def test_empty_or_missing_history(self):
        for hist in ({"window_s": 86400, "weather": []}, None):
            e = self.run_weather(hist24=hist)
            for i in ("w-r1", "w-r2", "w-tp", "w-tt", "w-th", "w-wind-trend"):
                self.assertIn("No History Yet", e[i]["innerHTML"], i)
            self.assertIn("0 Samples", e["w-r1"]["innerHTML"])
            self.assertNotRegex(json.dumps(e), r"NaN|undefined")



class WindCompass(unittest.TestCase):
    def run_js(self, call):
        script = re.findall(r"<script>(.*?)</script>", MODERN_HTML, re.S)[0]
        return json.loads(_node_run(_OVERVIEW_STUB + script + f"console.log(JSON.stringify({call}));"))

    def test_pointer_marks_from_bearing(self):
        svg = self.run_js("windCompass(90,true)")
        pts = lambda cls: [tuple(map(float, p.split(","))) for p in
                           re.search(rf'class="{cls}" points="([^"]+)"', svg).group(1).split()]
        self.assertTrue(all(x > 280 for x, _ in pts("from-mark")))  # ring marker on the east (FROM 90) side
        self.assertTrue(all(x > 220 for x, _ in pts("from-head")))  # arrowhead points to FROM
        self.assertIn('fill="#769231"', svg)
        tail = re.search(r'<line x1="([\d.]+)" y1="[\d.]+" x2="150.0" y2="150.0" stroke="#8C8F93"', svg)
        self.assertAlmostEqual(150 - float(tail.group(1)), 22, places=0)  # short tail opposite FROM
        self.assertTrue(svg.endswith('<circle cx="150" cy="150" r="7" fill="#6B6D6F"/></svg>'))
        self.assertIn('fill="#FAAB18"', self.run_js("windCompass(90,false)"))  # stale colour

    def test_no_value_no_pointer(self):
        self.assertNotIn("from-mark", self.run_js("windCompass(null,true)"))

    def test_overview_uses_pointer(self):
        e = _overview()
        self.assertIn('class="from-mark"', e["ov-a1"]["innerHTML"])


WAVES_IDS = ("v-sea", "v-dir", "v-cur", "v-trend-h", "v-tide", "v-params", "v-wave-sub", "v-tide-sub")
WAVES_CHARTS = ("v-trend-h", "v-wave-sub", "v-tide-sub")
WAVE_TIDE_IDS = tuple(i for i in WAVES_IDS if i != "v-cur")  # v-cur follows the current source


class WavesRender(unittest.TestCase):
    def run_waves(self, patch=None, drop=(), **js):
        return _tab("renderWaves()", patch, drop, **js)

    def test_dom_ids(self):
        for i in WAVES_IDS:
            self.assertIn(f'id="{i}"', MODERN_HTML)
        for gone in ("v-i-level", "v-i-temp", "v-i-cond", "v-now", "v-tide-temp", "v-tide-cond",
                     "v-tide-level", "v-trend-period", "v-trend-dir"):
            self.assertNotIn(f'id="{gone}"', MODERN_HTML)

    def test_full_render(self):
        e = self.run_waves()
        for i in WAVES_IDS:
            self.assertEqual(e[i]["className"].split()[0], "pn", i)
        sea = e["v-sea"]["innerHTML"]  # Hs / Hmax hero
        self.assertEqual(sea.count('class="hv2'), 2)
        self.assertIn("hv2 s-red", sea)  # Hs over its limit in the fixture
        self.assertEqual(sea.count('class="lbar'), 2)
        for i, unit in (("v-trend-h", "m"), ("v-wave-sub", "s"), ("v-tide-sub", "m")):
            self.assertRegex(e[i]["innerHTML"], f'class="y-unit"[^>]*>{unit}<', i)
        self.assertIn('class="lbar wend"', sea)  # tube ends at the Hs warning level
        self.assertIn("var(--hmax)", sea)  # Hmax series colour is orange
        self.assertIn('<span class="wl">Warning 1.5 m</span>', sea)
        self.assertIn("24 h Max", sea)
        d = e["v-dir"]["innerHTML"]
        self.assertIn('class="petal-hs"', d)
        self.assertIn('class="petal-hmax"', d)
        self.assertIn("(Peak)", d)
        self.assertIn("Rings 0–", d)
        c = e["v-cur"]["innerHTML"]
        self.assertIn("kts", c)
        self.assertIn("Towards", c)
        p = e["v-params"]["innerHTML"]
        self.assertIn('<table class="ot">', p)
        for lbl in ("ETAmax (Above Mean)", "Peak Period Tp", "Peak Frequency", "Mean Dir (From)"):
            self.assertIn(lbl, p, lbl)
        self.assertEqual(e["v-tide"]["innerHTML"].count("<svg"), 3)
        self.assertIn("Chart Datum", e["v-tide"]["innerHTML"])
        h = e["v-trend-h"]["innerHTML"]
        self.assertIn("stroke-dasharray", h)
        self.assertIn('class="lim-lbl"', h)
        self.assertIn("Hs Warning 1.5 m", h)
        self.assertNotRegex(json.dumps(e), r"NaN|undefined|null")

    def test_current_arrow(self):
        cur = {"status": "ok", "age_seconds": 2.0, "latest": {"received_at": "2026-12-06T06:28:00+00:00", "record_time": None,
               "temperature": 29.0, "bins": [{"depth": 8.0, "speed_kts": 0.4, "dir_deg": 166.0}],
               "rose": {"surface": {"depth": 8.0, "speed": 0.4, "direction": 166.0}, "middle": None, "deepest": None}, "grid": []},
               "history": []}
        c = self.run_waves({"current": cur})["v-cur"]["innerHTML"]
        self.assertIn('class="cur-arrow"', c)
        self.assertIn("(8 m)", c)
        self.assertIn("166°", c)
        self.assertIn("Rings 0–0.5 kts", c)

    def test_wave_sub_pills(self):
        sub = self.run_waves()["v-wave-sub"]["innerHTML"]
        self.assertIn("Wave Period", sub)
        self.assertIn('class="pill on" onclick="setWaveSub(\'period\')"', sub)
        self.assertIn("<path", sub)
        sub = self.run_waves(waveSub="dir")["v-wave-sub"]["innerHTML"]
        self.assertIn("Wave Direction", sub)
        self.assertIn('class="pill on" onclick="setWaveSub(\'dir\')"', sub)
        self.assertIn("<circle", sub)

    def test_tide_sub_pills(self):
        sub = self.run_waves()["v-tide-sub"]["innerHTML"]
        self.assertIn("Tide Level", sub)
        self.assertIn('class="pill on" onclick="setTideSub(\'level\')"', sub)
        self.assertIn("<path", sub)
        sub = self.run_waves(tideSub="temp")["v-tide-sub"]["innerHTML"]
        self.assertIn("Tide Temperature", sub)
        self.assertIn("<path", sub)
        sub = self.run_waves(tideSub="cond")["v-tide-sub"]["innerHTML"]
        self.assertIn("Tide Conductivity", sub)
        self.assertIn('class="pill on" onclick="setTideSub(\'cond\')"', sub)

    def test_stale_greyed(self):
        e = self.run_waves({"stale": {**{k: False for k in FRESHNESS}, "wave_tide": True}})
        for i in WAVE_TIDE_IDS:
            self.assertTrue(e[i]["className"].endswith(" stale"), i)
        self.assertFalse(e["v-cur"]["className"].endswith(" stale"))
        self.assertIn("Stale", e["v-sea"]["innerHTML"])

    def test_missing_shows_dash(self):
        e = self.run_waves({"limits": None}, drop=("wave_tide", "current"))
        self.assertIn("—", e["v-sea"]["innerHTML"])
        self.assertNotIn("<u ", e["v-sea"]["innerHTML"])  # no limits -> no limit tick
        self.assertNotIn("petal-hs", e["v-dir"]["innerHTML"])
        self.assertNotIn("cur-arrow", e["v-cur"]["innerHTML"])
        for i in WAVES_CHARTS:
            self.assertIn("No History Yet", e[i]["innerHTML"], i)
        self.assertNotRegex(json.dumps(e), r"NaN|undefined|null")

    def test_empty_history(self):
        wt = {"age_seconds": 3.0, "latest_wave": None, "latest_tide": None, "wave_history": [], "tide_history": []}
        e = self.run_waves({"wave_tide": wt})
        for i in WAVES_CHARTS:
            self.assertIn("No History Yet", e[i]["innerHTML"], i)

    def test_no_tide_sensor_depth_no_level_curve(self):
        e = self.run_waves({"tide_sensor_depth": None})
        self.assertIn("No History Yet", e["v-tide-sub"]["innerHTML"])
        self.assertIn("<path", self.run_waves({"tide_sensor_depth": None}, tideSub="temp")["v-tide-sub"]["innerHTML"])


OLD_CURRENT_IDS = ("c-roses", "c-levels", "c-profile", "c-arrows", "c-trend")
LEVEL_IDS = ("c-surf", "c-mid", "c-deep")
HIST_IDS = ("c-h-surf", "c-h-mid", "c-h-deep")
CURRENT_IDS = ("c-depth",) + LEVEL_IDS + HIST_IDS
_CURLIM = {"overall": "amber", "items": [{"key": "CurrentSpeedLimit", "label": "Current", "unit": "kts", "value": 1.3,
                                           "limit": 1.5, "status": "amber"}]}


class CurrentRender(unittest.TestCase):
    def run_current(self, patch=None, drop=()):
        real = modern_payload(_current_motion_model(), None, "", FRESHNESS)["current"]
        return _tab("renderCurrent()", {"current": real, "limits": _CURLIM, **(patch or {})}, drop)

    def test_dom_ids(self):
        for i in CURRENT_IDS:
            self.assertIn(f'id="{i}"', MODERN_HTML)
        for i in OLD_CURRENT_IDS:
            self.assertNotIn(f'id="{i}"', MODERN_HTML)

    def test_full_render(self):
        e = self.run_current()
        for i in CURRENT_IDS:
            self.assertEqual(e[i]["className"], "pn", i)
        d = e["c-depth"]["innerHTML"]
        self.assertIn("<polyline", d)
        self.assertEqual(d.count("rotate("), 30)  # one arrow per bin
        self.assertIn("\u00b0 Towards", d)
        self.assertIn(">kts<", d)
        self.assertNotIn("Limit", d)  # no current limit on this tab
        self.assertEqual(d.count('r="8"'), 3)  # surface, mid, deep dots
        for name in ("Surface", "Mid", "Deep"):
            self.assertIn(f">{name}</text>", d)
        for i, name in zip(LEVEL_IDS, ("Surface", "Mid", "Deep")):
            h = e[i]["innerHTML"]
            self.assertIn(f"{name} \u00b7 ", h)
            self.assertIn("cur-arrow", h)
            self.assertRegex(h, r"hv2[^>]*>\d\.\d\d<small>kts")
            self.assertRegex(h, r"\u2192 \d+\u00b0 Towards")
            self.assertRegex(h, r"\d+ m Below CD")
            self.assertNotIn('class="wl"', h, i)  # no limit tube
        self.assertIn('class="hv2" style="color:#E020E0', e["c-surf"]["innerHTML"])  # surface magenta, as the reference
        for i, name in zip(HIST_IDS, ("Surface", "Mid", "Deep")):
            h = e[i]["innerHTML"]
            self.assertIn(f"{name} \u00b7 Speed & Direction \u00b7 Last 30 Records", h)
            self.assertIn("<path", h)
            self.assertIn("<circle", h)
            self.assertRegex(h, r'class="y-unit"[^>]*>kts<')
            self.assertRegex(h, r'class="y2-unit"[^>]*>\u00b0<')
            self.assertIn(">360<", h)
            self.assertIn('class="dot-link"', h)  # direction dots joined by a dashed line
            self.assertIn('stroke-dasharray="4 4"', h)
            self.assertNotIn("Limit", h)
            self.assertNotIn(">0.00<", h)  # speed axis autoscaled to the data, not pinned to 0
        self.assertNotRegex(json.dumps(e), r"NaN|undefined|null")

    def test_chart2_right_axis_only_with_y2(self):
        e = self.run_current()
        self.assertNotIn("y2-unit", e["c-depth"]["innerHTML"])
        self.assertEqual(MODERN_HTML.count("o.y2?46:10"), 1)

    def test_stale_greyed(self):
        e = self.run_current({"stale": {**{k: False for k in FRESHNESS}, "current": True}})
        for i in CURRENT_IDS:
            self.assertTrue(e[i]["className"].endswith(" stale"), i)
        self.assertIn("Stale", e["c-surf"]["innerHTML"])

    def test_missing_shows_dash(self):
        e = self.run_current({"limits": None}, drop=("current",))
        for i in LEVEL_IDS:
            self.assertIn("\u2014", e[i]["innerHTML"], i)
            self.assertNotIn("cur-arrow", e[i]["innerHTML"], i)
        self.assertIn("\u2014", e["c-depth"]["innerHTML"])
        for i in HIST_IDS:
            self.assertIn("No History Yet", e[i]["innerHTML"], i)
        self.assertNotRegex(json.dumps(e), r"NaN|undefined|null")

    def test_empty_history(self):
        cur = modern_payload(_current_motion_model(), None, "", FRESHNESS)["current"]
        e = self.run_current({"current": {**cur, "history": []}})
        for i in HIST_IDS:
            self.assertIn("No History Yet", e[i]["innerHTML"], i)
        self.assertIn("<circle", e["c-depth"]["innerHTML"])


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
        self.assertRegex(now, r"Settled|Not Settled")
        self.assertIn("Pitch 3.5/3 deg", now)
        self.assertEqual(e["m-dials"]["innerHTML"].count("<svg"), 3)  # pitch + roll clinometer, heave tank
        self.assertIn("Pitch Clinometer", e["m-dials"]["innerHTML"])
        self.assertIn('fill="var(--red)"', e["m-dials"]["innerHTML"])  # needle coloured by limit status
        self.assertIn("CAP 437 Maxima", e["m-cap"]["innerHTML"])
        self.assertIn("Roll Max", e["m-cap"]["innerHTML"])
        self.assertRegex(e["m-trend-heave"]["innerHTML"], r'class="y-unit"[^>]*>m<')
        for i in ("m-trend-incl", "m-trend-heave"):
            self.assertIn("<path", e[i]["innerHTML"], i)
            self.assertIn('fill="var(--red)" opacity=".15"', e[i]["innerHTML"], i)
        self.assertIn("Window (", e["m-stats"]["innerHTML"])
        self.assertIn("Last Minute (", e["m-stats"]["innerHTML"])
        self.assertNotRegex(json.dumps(e), r"NaN|undefined|null|Infinity")

    def test_no_limits_no_bands_or_sectors(self):
        e = self.run_motion({"limits": None})
        self.assertNotIn("opacity", e["m-trend-incl"]["innerHTML"])
        self.assertNotIn("var(--red)", e["m-dials"]["innerHTML"])

    def test_stale_greyed(self):
        e = self.run_motion({"stale": {**{k: False for k in FRESHNESS}, "motion": True}})
        for i in MOTION_IDS:
            self.assertTrue(e[i]["className"].endswith(" stale"), i)
        self.assertIn("Stale", e["m-now"]["innerHTML"])

    def test_missing_shows_dash(self):
        e = _tab("renderMotion()", {"limits": None}, drop=("motion",))
        self.assertIn("\u2014", e["m-now"]["innerHTML"])
        self.assertIn("Settled \u2014", e["m-now"]["innerHTML"])
        self.assertIn("CAP 437 \u2014", e["m-cap"]["innerHTML"])
        self.assertIn("No History Yet", e["m-trend-incl"]["innerHTML"])
        self.assertIn("\u2014", e["m-stats"]["innerHTML"])
        self.assertNotRegex(json.dumps(e), r"NaN|undefined|null")

    def test_empty_history(self):
        real = modern_payload(_current_motion_model(), None, "", FRESHNESS)["motion"]
        e = self.run_motion(motion={**real, "history": []})
        for i in ("m-trend-incl", "m-trend-heave"):
            self.assertIn("No History Yet", e[i]["innerHTML"], i)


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
        self.assertEqual(settings.demo.seed_history_hours, 24)


class DesktopButton(unittest.TestCase):
    def test_open_web_dashboard_button(self):
        web = mock.Mock(address="http://localhost:8501")
        window = OperatorMainWindow(window_settings(), FakeRuntime([]), web, lambda url: QPushButton("stub"))
        window._timer.stop()
        buttons = [b for b in window.findChildren(QPushButton) if b.text() == "Open web dashboard"]
        self.assertEqual(len(buttons), 1)
        with mock.patch.object(pyside_dashboard.QDesktopServices, "openUrl") as open_url:
            buttons[0].click()
        self.assertEqual(open_url.call_args.args[0].toString(), "http://localhost:8501")


if __name__ == "__main__":
    unittest.main()
