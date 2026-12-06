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

from adcp_fixtures import GOLDEN_FRAME
from current_adcp import awac_layout, build_display, derive_setup, parse_awac
from motion import parse_tss1_line
from motion_fixtures import GOLDEN_40, REAL_EXAMPLES, T0, golden_times
from shared_model import SharedInputModel
from wave_tide import MidasDWRParser
from weather_snapshot import WeatherSnapshot
from web_dashboard import WEB_DASHBOARD_HTML, LocalWebDashboard, snapshot_payload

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
            with urlopen(dashboard.address + "/classic", timeout=5) as r:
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


def _current_motion_model():
    """T05 golden AWAC profile published 3x, T07 golden motion + minute close + real examples."""
    model = SharedInputModel()
    setup = derive_setup(6.8, 2.0, 2.0, 30)
    record = parse_awac(GOLDEN_FRAME, setup, awac_layout(30))
    for i in range(3):
        model.publish_current(record, build_display(record, setup),
                              datetime(2026, 11, 3, 21, 3, 24, tzinfo=timezone.utc)
                              + timedelta(seconds=10 * i))
    for line, t in zip(GOLDEN_40, golden_times()):
        r = parse_tss1_line(line, t)
        model.publish_motion(r) if r else model.reject_motion()
    model.take_motion_minute(T0 + timedelta(minutes=1))
    for i, line in enumerate(REAL_EXAMPLES):
        model.publish_motion(parse_tss1_line(line, T0 + timedelta(seconds=10 + i)))
    return model


def _render(state_js: str, extra: str = "") -> dict:
    out = _node_run(_STUB + _script() + f"""
const state={state_js};{extra}
renderCurrent(state);renderMotion(state);
console.log(JSON.stringify(Object.fromEntries(Object.entries(els).map(([k,v])=>[k,v.className===undefined?v.innerHTML:[v.innerHTML,v.className]]))));
""")
    return json.loads(out)


class CurrentMotionPageTests(unittest.TestCase):
    def test_static_strings(self):
        cur, mo = _page("current"), _page("motion")
        for s in ('<span id="current-status">Current source: N/A</span>',
                  'Water Temperature: <strong id="current-temp">N/A</strong>',
                  '<div id="current-error" class="message error"></div>',
                  "SPEED AND DIRECTION HISTORY", "CURRENT (TOWARDS)", "CURRENT PROFILE",
                  "DEPTH PROFILE",
                  "<th>Water Depth</th><th>Current Speed</th><th>Current Dir (to)</th>",
                  '<div id="current-footer" class="sub">Current Profile: no record</div>'):
            with self.subTest(s=s):
                self.assertIn(s, cur)
        for s in ('<span id="motion-status">Motion source: N/A</span>',
                  '<div id="motion-error" class="message error"></div>', "PITCH AND ROLL",
                  'Sensor Settled: <strong id="motion-settled">N/A</strong>', "CURRENT WINDOW",
                  "LAST MINUTE SUMMARY", "<th></th><th>AVG</th><th>MIN</th><th>MAX</th>",
                  "INCLINATION", "HEAVE AT SENSOR", "Heave (at sensor)",
                  'Logging Enabled: <strong id="motion-logging">N/A</strong>',
                  '<h2 id="motion-cap437">CAP 437: N/A</h2>'):
            with self.subTest(s=s):
                self.assertIn(s, mo)
        self.assertEqual(re.findall(r"<th>(.*?)</th>", mo.split('class="mo-cap"')[1]),
                         ["ROLL PORT", "ROLL STBD", "PITCH UP", "PITCH DOWN", "HEAVE"])

    def test_script_strings_and_functions(self):
        script = _script()
        for s in ("const CUR_COLORS={surface:'#E020E0',middle:'#F28C00',deepest:'#8A8AC8'}",
                  "const CUR_COLS={deepest:[1,2],middle:[3,4],surface:[5,6]}",
                  "Current Profile: no record", "Waiting for samples", "Last frame problem: ",
                  "Current source: N/A", "Current Profile at ", "(STALE)", "Motion source: N/A",
                  "CAP 437: N/A", "Previous Sixty Seconds", "Pitch Clinometer", "Roll Clinometer",
                  "Current Speed (kts)", "Current Direction To (°)", "Depth Below Chart Datum (m)",
                  'viewBox="0 0 440 190"', 'viewBox="0 0 220 218"', 'viewBox="0 0 250 420"',
                  'viewBox="0 0 420 190"', 'viewBox="0 0 200 200"', 'viewBox="0 0 170 220"'):
            with self.subTest(s=s):
                self.assertIn(s, script)
        for fn in ("curTrend(", "curRose(", "curTable(grid)", "curProfile(bins,dmax,smax)",
                   "curCaption(depth)", "motionNum(", "motionLed(", "motionTrend(", "motionDial(",
                   "motionTank("):
            with self.subTest(fn=fn):
                self.assertIn(f"function {fn}", script)

    def test_state_provides_what_the_page_reads(self):
        dashboard = LocalWebDashboard(_current_motion_model(), "127.0.0.1", 0)
        dashboard.start()
        try:
            with urlopen(dashboard.address + "/api/state", timeout=5) as r:
                state = json.loads(r.read())
        finally:
            dashboard.stop()
        cur, latest = state["current"], state["current"]["latest"]
        self.assertEqual((cur["status"], cur["error"]), ("connected", None))
        self.assertIsInstance(cur["age_seconds"], float)
        self.assertEqual(cur["last_update_time"], "21:03:44 UTC")
        self.assertEqual([len(row) for row in cur["history"]], [7, 7, 7])
        self.assertEqual((latest["data_format"], latest["record_time"], latest["temperature"]),
                         ("AWAC", "21:03:24 03-Nov-2026", 30.2))
        self.assertEqual(latest["received_at"][11:19], "21:03:44")
        self.assertEqual(len(latest["bins"]), 30)
        self.assertEqual(set(latest["bins"][0]), {"depth", "speed_kts", "dir_deg"})
        self.assertEqual({k: v["depth"] for k, v in latest["rose"].items()},
                         {"deepest": 66.8, "middle": 38.8, "surface": 10.8})
        self.assertEqual((latest["grid"][0], len(latest["grid"])), (["11m", "0.4kts", "126°"], 15))
        m = state["motion"]
        self.assertEqual((m["status"], m["source_format"], m["stale"], m["error"]),
                         ("connected", "TSS1", True, None))
        self.assertEqual(m["latest"], {"heave": 0.09, "pitch": 5.81, "roll": 4.01,
                                       "sensor_settled": True,
                                       "received_at": "2026-01-01T00:00:15+00:00"})
        self.assertIsNone(m["logging_enabled"])
        self.assertEqual(set(m["cap437"]) >= {"text", "roll_min", "roll_max", "pitch_max",
                                              "pitch_min", "max_heave"}, True)
        for key in ("window", "last_minute"):
            for k in ("heave", "pitch", "roll"):
                for s in ("avg", "min", "max"):
                    self.assertIn(f"{k}_{s}", m["statistics"][key])
        self.assertEqual(set(m["history"][0]), {"time", "heave", "pitch", "roll"})
        self.assertEqual(len(m["history"]), 9)

    def test_render_current_full(self):
        r = _render(json.dumps(snapshot_payload(_current_motion_model())))
        self.assertEqual(r["current-status"], "AWAC · Current source: connected")
        self.assertEqual(r["current-temp"], "30.20 °C")
        self.assertEqual(r["current-error"], "")
        self.assertEqual(r["current-updated"], "21:03:44 UTC")
        self.assertEqual(r["current-footer"], "Current Profile at 21:03:24 03-Nov-2026")
        trends = r["current-trends"]
        self.assertEqual(trends.count("<svg"), 3)
        self.assertEqual(trends.count("<polyline"), 3)
        self.assertEqual(trends.count('<rect x='), 3 + 9)  # plot bg + 3 direction squares each
        idx = [trends.index(f"{d}m below CD") for d in (11, 39, 67)]
        self.assertEqual(idx, sorted(idx))  # surface, middle, deepest
        self.assertIn("#E020E0", trends.split("<svg")[1])
        self.assertIn(">2.0</text>", trends)  # smax 2 (peak 0.71 <= 2)
        self.assertIn(">21:03:24</text>", trends)
        roses = r["current-roses"]
        self.assertEqual((roses.count("<svg"), roses.count(">2kts</text>"),
                          roses.count(">1kt</text>")), (3, 3, 3))
        self.assertIn("39m below CD", roses)
        rows = r["current-rows"].split("</tr>")[:-1]
        self.assertEqual(len(rows), 15)
        colored = {i: c for i, row in enumerate(rows) for c in ("#E020E0", "#F28C00", "#8A8AC8")
                   if c in row}
        self.assertEqual(colored, {0: "#E020E0", 7: "#F28C00", 14: "#8A8AC8"})
        self.assertIn("<td>11m</td><td>0.4kts</td><td>126°</td>", rows[0])
        self.assertIn("<td>67m</td><td>0.7kts</td><td>001°</td>", rows[14])
        profile = r["current-profile"]
        self.assertEqual(profile.count("<polyline"), 2)
        self.assertIn(">70</text>", profile)  # dmax = ceil(68.8/10)*10, ticks every 10
        self.assertNotIn(">65</text>", profile)

    def test_current_scale_rules_and_error(self):
        state = json.dumps(snapshot_payload(_current_motion_model()))
        r = _render(state, "state.current.latest.bins[0].speed_kts=2.3;"
                           "state.current.error='bad <crc>';")
        self.assertEqual(r["current-roses"].count(">3kts</text>"), 3)
        self.assertEqual(r["current-roses"].count(">1.5kt</text>"), 3)
        self.assertEqual(r["current-error"], "Last frame problem: bad &lt;crc&gt;")
        r = _render(state, "state.current.latest.bins[0].speed_kts=2;state.current.history[0][5]=4.01;")
        self.assertEqual(r["current-roses"].count(">5kts</text>"), 3)
        r = _render(state, "state.current.latest.bins[0].speed_kts=2;")
        self.assertEqual(r["current-roses"].count(">2kts</text>"), 3)
        r = _render(state, "state.current.latest.bins.forEach(b=>b.depth=3);"
                           "state.current.latest.record_time=null;")
        self.assertIn(">5</text>", r["current-profile"])  # dmax 10, ticks every 5
        self.assertIn(">10</text>", r["current-profile"])
        self.assertEqual(r["current-footer"], "Current Profile at 21:03:44 UTC")

    def test_render_current_empty(self):
        r = _render(json.dumps(snapshot_payload(SharedInputModel())))
        self.assertEqual(r["current-status"], "Current source: not_started")
        self.assertEqual((r["current-temp"], r["current-age"], r["current-updated"]),
                         ("N/A", "N/A", "N/A"))
        self.assertEqual(r["current-rows"], '<tr><td colspan="3">--</td></tr>')
        self.assertEqual(r["current-footer"], "Current Profile: no record")
        self.assertEqual(r["current-trends"].count("Waiting for samples"), 3)
        self.assertEqual(r["current-roses"].count("-- below CD"), 3)
        r = _render("{current:null,motion:null}")
        self.assertEqual(r["current-status"], "Current source: N/A")
        self.assertEqual(r["motion-status"], "Motion source: N/A")

    def test_render_motion_full(self):
        r = _render(json.dumps(snapshot_payload(_current_motion_model())))
        self.assertEqual(r["motion-status"], "TSS1 Motion source: connected (STALE)")
        self.assertEqual(r["motion-updated"], "00:00:15 UTC")
        self.assertEqual((r["motion-pitch"], r["motion-roll"], r["motion-heave"]),
                         ("5.81 °", "4.01 °", "0.09 m"))
        self.assertEqual(r["motion-settled"], "Yes")
        self.assertEqual(r["motion-settled-led"], ["", "led on"])
        self.assertEqual(r["motion-logging"], "N/A")
        self.assertEqual(r["motion-logging-led"], ["", "led"])
        self.assertEqual(r["motion-cap437"], "CAP 437 (Max over last 0.1 mins)")
        self.assertEqual(re.findall(r"<td>(.*?)</td>", r["motion-cap437-rows"]),
                         ["-25.2°", "10.0°", "36.6°", "-1.9°", "0.17 m"])
        self.assertEqual(r["motion-last-rows"],
                         "<tr><td>Heave (m)</td><td>0.00</td><td>0.00</td><td>0.00</td></tr>"
                         "<tr><td>Pitch (°)</td><td>-0.4</td><td>-0.4</td><td>-0.4</td></tr>"
                         "<tr><td>Roll (°)</td><td>1.4</td><td>1.4</td><td>1.4</td></tr>")
        self.assertIn("<tr><td>Heave (m)</td><td>-0.05</td><td>-0.17</td><td>0.09</td></tr>",
                      r["motion-window-rows"])
        incl, heave = r["motion-trend-incl"], r["motion-trend-heave"]
        self.assertEqual(incl.count("<polyline"), 4)  # 2 series x 2 segments (gap 3 s -> 10 s)
        self.assertEqual(heave.count("<polyline"), 2)
        for s in ("Previous Sixty Seconds", ">(°)</text>", ">Pitch</tspan>", ">Roll</tspan>"):
            self.assertIn(s, incl)
        self.assertIn(">(m)</text>", heave)
        self.assertIn(">Heave</tspan>", heave)
        self.assertIn("Pitch Clinometer", r["motion-dial-pitch"])
        self.assertIn("Roll Clinometer", r["motion-dial-roll"])
        self.assertIn('fill="#FAAB18"', r["motion-dial-pitch"])  # stale needle
        r = _render(json.dumps(snapshot_payload(_current_motion_model())),
                    "state.motion.stale=false;state.motion.error='x<y';"
                    "state.motion.cap437={text:'CAP 437 (Max over last 1.1 mins)',roll_min:-1.23,"
                    "roll_max:2.34,pitch_max:3.44,pitch_min:-4.56,max_heave:0.789};")
        self.assertEqual(r["motion-status"], "TSS1 Motion source: connected")
        self.assertEqual(r["motion-error"], "x&lt;y")
        self.assertEqual(re.findall(r"<td>(.*?)</td>", r["motion-cap437-rows"]),
                         ["-1.2°", "2.3°", "3.4°", "-4.6°", "0.79 m"])
        self.assertIn('fill="#E21836"', r["motion-dial-pitch"])
        self.assertIn('fill="#3B3D40"', r["motion-dial-roll"])

    def test_render_motion_empty(self):
        r = _render(json.dumps(snapshot_payload(SharedInputModel())))
        self.assertEqual(r["motion-status"], "Motion source: not_started")
        self.assertEqual((r["motion-pitch"], r["motion-roll"], r["motion-heave"],
                          r["motion-settled"], r["motion-logging"], r["motion-age"]),
                         ("N/A",) * 6)
        self.assertEqual(r["motion-settled-led"], ["", "led"])
        self.assertEqual(r["motion-cap437"], "CAP 437: N/A")
        self.assertEqual(re.findall(r"<td>(.*?)</td>", r["motion-cap437-rows"]), ["N/A"] * 5)
        self.assertEqual(r["motion-window-rows"].count("<td>N/A</td>"), 9)
        self.assertIn(">N/A</text>", r["motion-trend-incl"])
        self.assertNotIn("<polyline", r["motion-trend-heave"])
        self.assertEqual(r["motion-error"], "")

    def test_motion_geometry(self):
        out = _node_run(_STUB + _script() + """
const tip=s=>s.match(/<polygon points="([^ ]+)/)[1];
console.log(JSON.stringify({zero:tip(motionDial('Pitch Clinometer',0,false,'#E21836')),
  plus:tip(motionDial('Pitch Clinometer',20,false,'#E21836')),
  over:tip(motionDial('Pitch Clinometer',45,false,'#E21836')),
  minus:tip(motionDial('Pitch Clinometer',-20,false,'#E21836')),
  dial:motionDial('Roll Clinometer',null,false,'#3B3D40'),
  tankClamp:motionTank(5,false)===motionTank(2,false),tankStale:motionTank(1,true),
  tank:motionTank(0,false),
  single:motionTrend('(m)',[{time:'2026-01-01T00:00:00Z',heave:1},{time:'2026-01-01T00:00:05Z',heave:2},
    {time:'2026-01-01T00:00:06Z',heave:3}],[['heave','Heave','#1F4FD8']],2)}));
""")
        r = json.loads(out)
        self.assertEqual(r["zero"], "100.0,168.0")  # bottom-centre zero, needle r-22
        self.assertEqual(r["plus"], "168.0,100.0")
        self.assertEqual(r["over"], r["plus"])  # clamped at +-20
        self.assertEqual(r["minus"], "32.0,100.0")
        for n in (-20, -10, 0, 10, 20):
            self.assertIn(f">{n}</text>", r["dial"])
        self.assertNotIn("<polygon", r["dial"])
        self.assertTrue(r["tankClamp"])
        self.assertIn("#FAAB18", r["tankStale"])
        self.assertNotIn("#FAAB18", r["tank"])
        for n in (-2, -1, 0, 1, 2):
            self.assertIn(f">{n}</text>", r["tank"])
        self.assertIn(">Heave</text>", r["tank"])
        self.assertEqual((r["single"].count("<circle"), r["single"].count("<polyline")), (1, 1))


if __name__ == "__main__":
    unittest.main()
