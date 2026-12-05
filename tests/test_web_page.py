"""Web page shell + Meteorology page (SPEC 6.B §2, §3.1, §5, §6, §11)."""
import re
import shutil
import subprocess
import tempfile
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import urlopen

from shared_model import SharedInputModel
from wave_tide import MidasDWRParser
from weather_snapshot import WeatherSnapshot
from web_dashboard import WEB_DASHBOARD_HTML, LocalWebDashboard

SVF = Path(__file__).resolve().parents[1] / "data" / "MidasDWR_261102102133_SVF.txt"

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


def _svf_model(at=datetime(2026, 11, 2, 10, 22, tzinfo=timezone.utc)):
    """BLOCK_A/TIDE_A plus the second SVF block as history (SPEC 6.B §7, §8)."""
    parser = MidasDWRParser()
    model = SharedInputModel()
    with open(SVF, newline="") as f:
        for i, line in enumerate(f):
            record = parser.parse_line(line, at + timedelta(minutes=i))
            if record is not None:
                model.publish_wave_tide(record)
    return model


def _node_run(source: str) -> str:
    node = shutil.which("node")
    if node is None:
        raise unittest.SkipTest("node not installed")
    result = subprocess.run([node, "-e", source], capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return result.stdout


# Stub DOM: every element exists so render functions can run under node.
_STUB = """
const els={};
const document={getElementById:id=>(els[id]=els[id]||{innerHTML:'',clientWidth:0,style:{}}),
  querySelectorAll:()=>[]};
let fetch=()=>new Promise(()=>{});
const setInterval=()=>0;
"""


class WaveTidePageTests(unittest.TestCase):
    def test_static_strings(self):
        wave, tide = _page("wave"), _page("tide")
        for s in ('<span id="wave-status">Wave source: N/A</span>', "SEA STATE",
                  '<div class="sub" id="sea-state">No wave record available</div>',
                  "Significant Wave Height (Hs)", "Maximum Wave Height (Hmax)",
                  "WAVE HEIGHT AND DIRECTION (FROM)", "CURRENT SPEED AND DIRECTION (TOWARDS)",
                  'id="current-parameters" class="current-rows"',
                  'id="wave-parameters" class="kpis secondary"', "WAVE PARAMETERS",
                  "WAVE TRENDS", '<div class="kpis primary">'):
            with self.subTest(s=s):
                self.assertIn(s, wave)
        for s in ('<span id="tide-status">Tide source: N/A</span>',
                  '<h2 id="tide-title">TIDE DATA</h2>',
                  "<th>Parameter</th><th>Value</th><th>Unit</th>", "WATER LEVEL / CHART DATUM",
                  "TEMPERATURE", "CONDUCTIVITY", '<div class="readout" id="tide-temp-value">--</div>',
                  '<div class="readout" id="tide-cond-value">--</div>'):
            with self.subTest(s=s):
                self.assertIn(s, tide)
        self.assertNotIn('id="wave-tp"', HTML)
        self.assertNotIn('id="wave-direction"', HTML)

    def test_script_strings_and_functions(self):
        script = _script()
        for fn in ("field(record,name)", "parameterField(record,def)", "renderField(item)",
                   "renderRose(id,series,names,colors,emptyText,mode)", "drawTrend(",
                   "waterLevelGauge(depth,sensorDepth,fresh)", "conductivityDial(value,fresh,"):
            with self.subTest(fn=fn):
                self.assertIn(f"function {fn}", script)
        for s in ("'Wave direction unavailable in fixture','wave'",
                  "'Current speed/direction unavailable in fixture','current'",
                  "No wave direction from source",
                  "Height values available; directional field unavailable",
                  "Latest sample of ${directed.length}; ring scale from ${names.join(' / ')} history",
                  "Ring scale 0 - ${max}", "'unit not established'", "Waiting for samples",
                  "Wave/Tide source: N/A", "'Tide/Wave'", "No wave record available",
                  "Tide source: N/A", "TIDE DATA AT ${tide.received_at.slice(11,19)} UTC",
                  "vscale(temp,0,40,5,'#E5601F','#E21836',true)", "conductivityDial(cond,tideFresh,0,60)",
                  "['Hs','Hmax'],['#009DD9','#FAAB18']", "['Current Speed'],['#E21836']",
                  "text('wave-tp',", "text('wave-direction',", "Chart Datum", "mS/cm",
                  'viewBox="0 0 340 340"', 'viewBox="0 0 300 240"', "#00B2BD", "#00708C",
                  "#003653", 'stroke-dasharray="3 3"'):
            with self.subTest(s=s):
                self.assertIn(s, script)

    def test_state_provides_what_the_page_reads(self):
        model = _svf_model()
        dashboard = LocalWebDashboard(model, "127.0.0.1", 0, tide_sensor_depth=4.27)
        dashboard.start()
        try:
            with urlopen(dashboard.address + "/api/state", timeout=5) as r:
                state = json.loads(r.read())
        finally:
            dashboard.stop()
        self.assertEqual(state["tide_sensor_depth"], 4.27)
        ws, defs = state["wave_tide"], state["parameter_definitions"]
        self.assertEqual(ws["status"], "connected")
        wave, tide = ws["latest_wave"], ws["latest_tide"]
        self.assertEqual((wave["source_format"], tide["source_format"]), ("MidasDWR", "MidasDWR"))
        self.assertEqual((len(ws["wave_history"]), len(ws["tide_history"])), (2, 2))

        def resolve(record, aliases):
            names = {f["name"].lower(): f for f in record["fields"]}
            return next((names[a.lower()] for a in aliases if a.lower() in names), None)

        for d in defs["wave"]:
            with self.subTest(wave=d["label"]):
                f = resolve(wave, d["aliases"])
                self.assertIsNotNone(f)
                self.assertIn("display_unit", f)
        self.assertEqual(resolve(wave, ["SigWaveHeight", "Hs"])["display_unit"], "m")
        self.assertEqual(resolve(wave, ["PeakDirection"])["value"], 129.2)
        for label in ("Mean Water Level (p)", "Depth Standard Deviation (pd)",
                      "Mean Temperature (T)", "Temperature Standard Deviation (Td)"):
            d = next(d for d in defs["tide"] if d["label"] == label)
            self.assertIsNotNone(resolve(tide, d["aliases"]), label)
        for d in defs["current"][:3]:
            self.assertIsNotNone(resolve(tide, d["aliases"]), d["label"])
        self.assertEqual(set(tide["current_vector"]), {"speed", "direction"})
        self.assertTrue(all(r["current_vector"] for r in ws["tide_history"]))
        self.assertRegex(tide["received_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")

    def test_render_wave_and_tide_in_node(self):
        from web_dashboard import snapshot_payload
        state = json.dumps(snapshot_payload(_svf_model(), 4.27))
        out = _node_run(_STUB + _script() + f"""
renderWave({state});
renderWave({{wave_tide:null,tide_sensor_depth:null,parameter_definitions:{{wave:[],current:[],tide:[]}}}});
const empty=JSON.parse(JSON.stringify(els));
renderWave({state});
console.log(JSON.stringify({{full:els,empty,
  field:renderField({{value:1.42,display_unit:null}}),field2:renderField({{value:10,display_unit:'m'}}),
  na:renderField(undefined),nice:[0,0.7,1,1.2,2.1,3,6,11].map(niceCeil)}}));
""")
        r = json.loads(out)
        self.assertEqual(r["field"], '1.42<span class="unit">unit not established</span>')
        self.assertEqual(r["field2"], '10<span class="unit">m</span>')
        self.assertEqual(r["na"], "N/A")
        self.assertEqual(r["nice"], [1, 1, 1, 2, 2.5, 5, 10, 20])
        full, empty = {k: v["innerHTML"] for k, v in r["full"].items()}, \
            {k: v["innerHTML"] for k, v in r["empty"].items()}
        self.assertEqual(full["wave-status"], "MidasDWR source: connected")
        self.assertEqual(full["sea-state"], "Latest MidasDWR wave record at 10:39:00 UTC")
        self.assertEqual(full["wave-rose-note"],
                         "Latest sample of 2; ring scale from Hs / Hmax history")
        self.assertIn("From 129.2°", full["wave-rose"])
        self.assertEqual(full["current-rose-note"],
                         "Latest sample of 2; ring scale from Current Speed history")
        self.assertIn("Towards ", full["current-rose"])
        self.assertEqual(full["wave-parameters"].count('class="card"'), 6)
        self.assertIn("Mean Zero Up-Crossing Period (Tz)", full["wave-parameters"])
        self.assertNotIn("Peak Direction", full["wave-parameters"])
        self.assertIn('<span class="unit">kts</span>', full["current-parameters"])
        self.assertEqual(full["current-parameters"].count("current-row"), 5)
        self.assertEqual(full["wave-trends"].count("<polyline"), 3)
        self.assertEqual(full["tide-title"], "TIDE DATA AT 10:31:00 UTC")
        self.assertEqual(full["tide-status"], "MidasDWR tide source: connected")
        self.assertEqual(full["tide-rows"].count("<tr>"), 8)
        self.assertIn("<td>Mean Temperature (T)</td><td>29.761</td><td>°C</td>", full["tide-rows"])
        self.assertEqual(full["tide-temp-value"], "29.76 °C")
        self.assertEqual(full["tide-cond-value"], "--")
        self.assertIn("Sensor 4.3 m below CD", full["tide-level"])
        self.assertIn("m above CD", full["tide-level"])
        self.assertIn("wave-tp", full)
        # empty state (SPEC 6.B §11)
        self.assertEqual(empty["wave-status"], "Wave/Tide source: N/A")
        self.assertEqual(empty["sea-state"], "No wave record available")
        self.assertEqual(empty["wave-hs"], "N/A")
        self.assertEqual(empty["wave-rose-note"], "Wave direction unavailable in fixture")
        self.assertEqual(empty["current-rose-note"], "Current speed/direction unavailable in fixture")
        self.assertIn("Waiting for samples", empty["wave-trends"])
        self.assertEqual(empty["tide-status"], "Tide source: N/A")
        self.assertEqual(empty["tide-title"], "TIDE DATA")
        self.assertEqual((empty["tide-temp-value"], empty["tide-cond-value"]), ("--", "--"))
        self.assertIn(">--</text>", empty["tide-level"])

    def test_rose_bar_fallback_in_node(self):
        out = _node_run(_STUB + _script() + """
renderRose('wave-rose',[[null,1.5,3]],['Hs','Hmax'],['#009DD9','#FAAB18'],'Wave direction unavailable in fixture','wave');
console.log(JSON.stringify([els['wave-rose'].innerHTML,els['wave-rose-note'].innerHTML]));
""")
        rose, note = json.loads(out)
        self.assertEqual(note, "Height values available; directional field unavailable")
        self.assertIn('<div class="rose-bar hs" style="width:50%">Hs 1.500</div>', rose)
        self.assertIn('<div class="rose-bar hmax" style="width:100%">Hmax 3.000</div>', rose)
        self.assertIn("No wave direction from source", rose)


if __name__ == "__main__":
    unittest.main()
