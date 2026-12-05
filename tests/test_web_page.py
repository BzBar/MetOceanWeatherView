"""Web page shell + Meteorology page (SPEC 6.B §2, §3.1, §5, §6, §11)."""
import re
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

from shared_model import SharedInputModel
from weather_snapshot import WeatherSnapshot
from web_dashboard import WEB_DASHBOARD_HTML, LocalWebDashboard

HTML = WEB_DASHBOARD_HTML

PAGE_IDS = {
    "meteorology": ["connection", "age", "updated", "compass1", "direction1", "dial1", "wind1",
                    "gust1", "compass2", "direction2", "dial2", "wind2", "gust2", "baro",
                    "pressure", "thermo", "temperature", "humid", "humidity", "summary-title",
                    "led-timeout", "summary-row", "notice"],
    "wave": ["wave-status", "wave-age", "wave-updated", "sea-state", "wave-hs", "wave-hmax",
             "wave-rose", "wave-rose-note", "current-rose", "current-rose-note",
             "current-parameters", "wave-parameters", "wave-trends"],
    "tide": ["tide-status", "tide-age", "tide-updated", "tide-title", "tide-rows", "tide-level",
             "tide-temp", "tide-temp-value", "tide-cond", "tide-cond-value"],
    "current": ["current-status", "current-age", "current-updated", "current-temp",
                "current-error", "current-trends", "current-roses", "current-rows",
                "current-footer", "current-profile"],
    "motion": ["motion-status", "motion-age", "motion-updated", "motion-error",
               "motion-trend-incl", "motion-settled-led", "motion-settled", "motion-trend-heave",
               "motion-window-rows", "motion-last-rows", "motion-pitch", "motion-dial-pitch",
               "motion-roll", "motion-dial-roll", "motion-tank", "motion-heave",
               "motion-logging-led", "motion-logging", "motion-cap437", "motion-cap437-rows"],
}


def _script() -> str:
    scripts = re.findall(r"<script>(.*?)</script>", HTML, re.S)
    assert len(scripts) == 1, len(scripts)
    return scripts[0]


def _page(name: str) -> str:
    match = re.search(rf'<main id="{name}" class="page"( hidden)?>(.*?)</main>', HTML, re.S)
    assert match, name
    return match.group(2)


class ShellTests(unittest.TestCase):
    def test_title_header_nav(self):
        self.assertIn("<title>MetRTGen2 | Meteorology</title>", HTML)
        self.assertIn('<div class="eyebrow">METRTGEN2 / LOCAL READ-ONLY VIEW</div><h1>Meteorology</h1>', HTML)
        self.assertIn('<meta name="viewport" content="width=device-width,initial-scale=1">', HTML)
        buttons = re.findall(r'<button[^>]*data-page="(\w+)"[^>]*>(\w+)</button>', HTML)
        self.assertEqual(buttons, [("meteorology", "Meteorology"), ("wave", "Wave"),
                                   ("tide", "Tide"), ("current", "Current"), ("motion", "Motion")])
        self.assertIn('class="active" data-page="meteorology"', HTML)
        self.assertIn("function setPage(name)", HTML)

    def test_five_pages_only_met_visible(self):
        mains = re.findall(r'<main id="(\w+)" class="page"( hidden)?>', HTML)
        self.assertEqual(mains, [("meteorology", ""), ("wave", " hidden"), ("tide", " hidden"),
                                 ("current", " hidden"), ("motion", " hidden")])

    def test_every_dom_id_on_its_page(self):
        for page, ids in PAGE_IDS.items():
            body = _page(page)
            for dom_id in ids:
                with self.subTest(page=page, id=dom_id):
                    self.assertEqual(len(re.findall(rf'id="{dom_id}"', HTML)), 1)
                    self.assertIn(f'id="{dom_id}"', body)

    def test_palette_and_breakpoints(self):
        for decl in ("color-scheme:light", "--bg:#EDEDEE", "--panel:#FFFFFF", "--line:#DBDCDD",
                     "--text:#0B2D71", "--muted:#6B6D6F", "--accent:#0B2D71",
                     "--chevron-red:#E21836", "--stale:#FAAB18", "--ok:#769231", "--bad:#E21836",
                     "--speed:#0066B2", "--gust:#E21836", 'font:15px/1.4 "Segoe UI",sans-serif',
                     "clamp(25px,4vw,38px)", "repeat(auto-fit,minmax(300px,1fr))",
                     "min-width:760px", "border-bottom:4px solid #E21836"):
            with self.subTest(decl=decl):
                self.assertIn(decl, HTML)
        for width in (560, 700, 820, 980, 1180):
            self.assertIn(f"@media (max-width:{width}px)", HTML)

    def test_no_external_resources(self):
        self.assertNotIn("http://", HTML)
        self.assertNotIn("https://", HTML)
        self.assertNotIn("@import", HTML)
        self.assertNotRegex(HTML, r"<(link|img)\b")


class MeteorologyTests(unittest.TestCase):
    def test_exact_strings(self):
        met = _page("meteorology")
        for s in ("Waiting for SharedInputModel...", "Rolling Summary: waiting for data",
                  "ANEMOMETER 1", "Starboard", "ANEMOMETER 2", "Port", "WEATHER STATION",
                  "Pressure / Temperature / Humidity", "Wind Direction (from)",
                  "Barometric Pressure", '<span class="led" id="led-timeout"></span>Port Timeout',
                  '<span class="led"></span>Logging: N/A', '<td colspan="10">--</td>'):
            with self.subTest(s=s):
                self.assertIn(s, met)
        script = _script()
        for s in ('<span class="error">Dashboard connection unavailable.</span>',
                  "No valid weather snapshot is available.",
                  "Live values are read from the shared acquisition snapshot.",
                  "Rolling Summary (${history.length} samples) at ${weather.observed_time}",
                  "fetch('/api/state',{cache:'no-store'})", "throw new Error('HTTP '+"):
            with self.subTest(s=s):
                self.assertIn(s, script)

    def test_table_headers(self):
        headers = re.findall(r"<th>(.*?)</th>", _page("meteorology"))
        self.assertEqual(headers, ["AVG TEMP<br>°C", "AVG PRESSURE<br>hPa", "AVG HUMIDITY<br>%",
                                   "RAINFALL<br>(cum)", "AVG WIND<br>SPEED 1", "AVG WIND<br>DIR 1",
                                   "WIND<br>GUST 1", "AVG WIND<br>SPEED 2", "AVG WIND<br>DIR 2",
                                   "WIND<br>GUST 2"])

    def test_refresh_cadence_and_freshness(self):
        script = _script()
        self.assertIn("refresh(); setInterval(refresh, 1000);", script)
        limit = re.search(r"state\.data_age_seconds\s*<=\s*(\d+)", script)
        self.assertIsNotNone(limit)
        self.assertLessEqual(int(limit.group(1)), 10)
        self.assertIn("history.length>360", script)
        for fn in ("text(id, html)", "fmt(n,d=1)", "escapeHtml(", "face(", "needle(", "compass(",
                   "speedDial(", "baroDial(", "vscale(", "render(state)", "summarize(weather)",
                   "renderWave(state)", "renderCurrent(state)", "renderMotion(state)"):
            with self.subTest(fn=fn):
                self.assertIn(f"function {fn}", script)

    def test_gauge_geometry_literals(self):
        script = _script()
        for s in ("viewBox=\"0 0 300 300\"", "viewBox=\"0 0 300 235\"",
                  "M150 108 C173 128 173 192 166 192 L134 192 C127 192 127 128 150 108 Z",
                  "rgba(0,102,178,.10)", "#E5601F", "#8C8F93",
                  "[0,[118,146,49]],[0.3,[118,146,49]],[0.5,[250,171,24]],[0.67,[229,96,31]],"
                  "[0.83,[226,24,54]],[1,[226,24,54]]",
                  "vscale(w.temperature,0,50,10,'#E5601F','#E21836',true)",
                  "vscale(w.humidity,0,100,20,'#009DD9','#0066B2',false)"):
            with self.subTest(s=s):
                self.assertIn(s, script)

    def test_script_parses(self):
        script = _script()
        node = shutil.which("node")
        if node is None:
            for o, c in ("()", "[]", "{}"):
                self.assertEqual(script.count(o), script.count(c))
            self.skipTest("node not installed; only bracket balance checked")
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
            f.write(script)
        try:
            result = subprocess.run([node, "--check", f.name], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
        finally:
            Path(f.name).unlink()

    def test_root_serves_page(self):
        model = SharedInputModel()
        model.publish_weather(WeatherSnapshot(
            observed_at=datetime.now(timezone.utc), version=1, wind_speed_1=8.8,
            wind_direction_1=255.8, wind_gust_1=7.7, wind_speed_2=6.0, wind_direction_2=236.0,
            wind_gust_2=5.8, temperature=29.5, humidity=67.0, pressure=1006.0, rainfall=0.0,
            raw_message="raw"))
        dashboard = LocalWebDashboard(model, "127.0.0.1", 0)
        dashboard.start()
        try:
            with urlopen(dashboard.address + "/", timeout=5) as r:
                self.assertEqual(r.read().decode("utf-8"), HTML)
        finally:
            dashboard.stop()


if __name__ == "__main__":
    unittest.main()
