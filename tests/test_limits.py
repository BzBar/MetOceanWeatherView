"""Operational limits: config parsing, status logic, /api/modern shape (PHASE3_DESIGN §4; T24)."""
import http.client
import json
import textwrap
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS

from config import ConfigurationError, OperationalLimits, load_settings
from operational_limits import evaluate
from shared_model import SharedInputModel
from test_config import SHIPPED, SYSTEM, PORT_SOURCE, TempIni
from web_dashboard import LocalWebDashboard

NOW = datetime(2026, 12, 6, 12, 0, 0, tzinfo=timezone.utc)
FRESH = {"met": 5.0, "wave_tide": 1800.0, "current": 900.0, "motion": 60.0}


class ConfigParsing(TempIni, unittest.TestCase):
    def load(self, section):
        return load_settings(self.write(SYSTEM + PORT_SOURCE + section))

    def test_absent_is_none(self):
        self.assertIsNone(self.load("").operational_limits)

    def test_parses_with_default_fraction(self):
        s = self.load("[Operational_Limits]\nHsLimit = 1.5\nRollLimit = 3\n")
        self.assertEqual(s.operational_limits, OperationalLimits(0.8, {"HsLimit": 1.5, "RollLimit": 3.0}))

    def test_section_without_limit_keys_is_none(self):
        self.assertIsNone(self.load("[Operational_Limits]\nAmberFraction = 0.5\n").operational_limits)

    def test_amber_fraction(self):
        self.assertEqual(self.load("[Operational_Limits]\nAmberFraction = 0.5\nHsLimit = 1\n")
                         .operational_limits.amber_fraction, 0.5)

    def test_errors(self):
        for body in ("Bogus = 1", "HsLimit = abc", "HsLimit = 0", "HsLimit = -1",
                     "AmberFraction = 0\nHsLimit = 1", "AmberFraction = 1\nHsLimit = 1"):
            with self.subTest(body=body), self.assertRaises(ConfigurationError):
                self.load("[Operational_Limits]\n" + body + "\n")

    def test_shipped_and_demo_have_placeholder_section(self):
        for ini in (SHIPPED, SHIPPED.with_name("metrtgen2_demo.ini")):
            limits = load_settings(ini).operational_limits
            self.assertEqual(limits.amber_fraction, 0.8)
            self.assertEqual(len(limits.limits), 8)


def snap(wave_age=None, wind=(8.0, 6.0), gust=(9.0, 7.0), hs=1.0, hmax=2.0, pitch=-1.0, roll=2.0, heave=-1.0, cur=0.5, age=1.0):
    ts = NOW - timedelta(seconds=age)
    weather = NS(wind_speed_1=wind[0], wind_speed_2=wind[1], wind_gust_1=gust[0], wind_gust_2=gust[1])
    wave = NS(received_at=NOW - timedelta(seconds=age if wave_age is None else wave_age), value=lambda n: {"SigWaveHeight": hs, "MaxWaveHeight": hmax}[n])
    rose = {"surface": NS(speed=cur)}
    return NS(weather=weather, last_weather_update_utc=ts,
              wave_tide=NS(latest_wave=wave, last_update_utc=ts),
              current=NS(latest=NS(display=NS(rose=rose)), last_update_utc=ts),
              motion=NS(latest=NS(pitch=pitch, roll=roll, heave=heave), last_update_utc=ts))


def run(keys, **kw):
    report = evaluate(snap(**kw), OperationalLimits(0.8, keys), FRESH, NOW)
    return report, {i["key"]: i for i in report["items"]}


class Status(unittest.TestCase):
    def test_boundaries(self):
        for hs, status in ((1.19, "green"), (1.2, "amber"), (1.49, "amber"), (1.5, "red"), (2.0, "red")):
            with self.subTest(hs=hs):
                _, items = run({"HsLimit": 1.5}, hs=hs)
                self.assertEqual(items["HsLimit"]["status"], status)

    def test_item_shape(self):
        _, items = run({"HsLimit": 1.5}, hs=1.0)
        self.assertEqual(items["HsLimit"], {"key": "HsLimit", "label": "Hs", "unit": "m",
                                            "value": 1.0, "limit": 1.5, "status": "green"})

    def test_wind_is_max_of_two(self):
        _, items = run({"WindSpeedLimit": 10, "WindGustLimit": 10}, wind=(3.0, 9.0), gust=(11.0, 2.0))
        self.assertEqual(items["WindSpeedLimit"]["value"], 9.0)
        self.assertEqual(items["WindSpeedLimit"]["status"], "amber")
        self.assertEqual(items["WindGustLimit"]["status"], "red")

    def test_wind_one_sensor_missing_uses_other(self):
        _, items = run({"WindSpeedLimit": 10}, wind=(None, 4.0))
        self.assertEqual(items["WindSpeedLimit"]["value"], 4.0)

    def test_absolute_motion_and_current(self):
        _, items = run({"PitchLimit": 3, "RollLimit": 3, "HeaveLimit": 2, "CurrentSpeedLimit": 1.5, "HmaxLimit": 2.5},
                       pitch=-3.0, roll=-1.0, heave=-1.7, cur=0.2, hmax=2.5)
        self.assertEqual([items[k]["status"] for k in ("PitchLimit", "RollLimit", "HeaveLimit",
                                                       "CurrentSpeedLimit", "HmaxLimit")],
                         ["red", "green", "amber", "green", "red"])
        self.assertEqual(items["PitchLimit"]["value"], 3.0)

    def test_only_configured_keys(self):
        report, _ = run({"HsLimit": 1.5})
        self.assertEqual(len(report["items"]), 1)

    def test_stale_and_missing_are_unknown(self):
        _, items = run({"HsLimit": 1.5, "PitchLimit": 3}, age=1000.0)  # wave ok(1800), motion stale(60)
        self.assertEqual(items["HsLimit"]["status"], "green")
        self.assertEqual(items["PitchLimit"]["status"], "unknown")
        self.assertIsNone(items["PitchLimit"]["value"])
        _, items = run({"HsLimit": 1.5}, hs=None)
        self.assertEqual(items["HsLimit"]["status"], "unknown")

    def test_old_wave_with_fresh_tide_is_unknown(self):
        s = snap(wave_age=2000.0)  # wave_tide.last_update_utc is fresh (tide record), wave record is not
        report = evaluate(s, OperationalLimits(0.8, {"HsLimit": 1.5, "HmaxLimit": 2.5}), FRESH, NOW)
        self.assertEqual({i["status"] for i in report["items"]}, {"unknown"})

    def test_non_finite_is_unknown(self):
        for bad in (float("nan"), float("inf")):
            _, items = run({"HsLimit": 1.5}, hs=bad)
            self.assertEqual(items["HsLimit"]["status"], "unknown")
            self.assertIsNone(items["HsLimit"]["value"])

    def test_no_data_at_all_is_unknown(self):
        empty = NS(weather=None, last_weather_update_utc=None, wave_tide=NS(latest_wave=None, last_update_utc=None),
                   current=NS(latest=None, last_update_utc=None), motion=NS(latest=None, last_update_utc=None))
        report = evaluate(empty, OperationalLimits(0.8, {k: 1.0 for k in (
            "WindSpeedLimit", "HsLimit", "PitchLimit", "CurrentSpeedLimit")}), FRESH, NOW)
        self.assertEqual({i["status"] for i in report["items"]}, {"unknown"})
        self.assertEqual(report["overall"], "unknown")

    def test_overall_ordering(self):
        for hs, pitch, expected in ((1.0, 1.0, "green"), (1.2, 1.0, "amber"), (1.2, 3.0, "red")):
            report, _ = run({"HsLimit": 1.5, "PitchLimit": 3}, hs=hs, pitch=pitch)
            self.assertEqual(report["overall"], expected)
        report, _ = run({"HsLimit": 1.5, "PitchLimit": 3}, hs=1.0, pitch=None)
        self.assertEqual(report["overall"], "unknown")
        report, _ = run({"HsLimit": 1.5, "PitchLimit": 3}, hs=1.2, pitch=None)
        self.assertEqual(report["overall"], "amber")  # amber outranks unknown
        report, _ = run({"HsLimit": 1.5, "PitchLimit": 3}, hs=1.6, pitch=None)
        self.assertEqual(report["overall"], "red")


class ApiShape(unittest.TestCase):
    def get(self, **kw):
        d = LocalWebDashboard(SharedInputModel(), "127.0.0.1", 0, **kw)
        d.start()
        self.addCleanup(d.stop)
        host, port = d.address.removeprefix("http://").rsplit(":", 1)
        c = http.client.HTTPConnection(host, int(port), timeout=5)
        c.request("GET", "/api/modern")
        return json.loads(c.getresponse().read())

    def test_null_without_section(self):
        self.assertIsNone(self.get()["limits"])

    def test_report_with_section(self):
        limits = self.get(limits=OperationalLimits(0.8, {"HsLimit": 1.5}))["limits"]
        self.assertEqual(limits["overall"], "unknown")
        self.assertEqual(limits["items"][0]["key"], "HsLimit")
        self.assertEqual(limits["items"][0]["status"], "unknown")
