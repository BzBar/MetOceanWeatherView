"""Desktop shell: StatusBar, SensorTabs, window wiring, launcher (SPEC 6.A §1-§5, §11, §12; 6.B §1.1)."""
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PySide6.QtWidgets import QApplication, QDockWidget, QWidget

import pyside_dashboard
import run_dashboard
from config import SensorConfig, WindSensorConfig, WindSensorNames
from pyside_dashboard import OperatorMainWindow, PlaceholderSensorPage, SensorTabs, StatusBar
from shared_model import SharedInputModel

APP = QApplication.instance() or QApplication([])

GREEN, AMBER, RED, GREY, NAVY = "#769231", "#FAAB18", "#E21836", "#6B6D6F", "#0B2D71"


MET_SETTINGS = dict(sensor=SimpleNamespace(freshness_threshold_seconds=5.0), wind_sensor=WindSensorConfig(),
                    wind_sensor_names=WindSensorNames())


def label(color, text):
    return f'<span style="color:{color}">●</span> {text}'


def tab_settings(*sensors, head_depth=None):
    return SimpleNamespace(sensors=sensors, tide_wave=SimpleNamespace(head_depth=head_depth), **MET_SETTINGS)


class StatusBarTest(unittest.TestCase):
    def status(self, age=None, connection="connected", threshold=10.0):
        bar = StatusBar(threshold)
        updated = None if age is None else datetime.now(timezone.utc) - timedelta(seconds=age)
        bar.update_status(SimpleNamespace(connection_status=connection, last_weather_update_utc=updated))
        return [lbl.text() for lbl in bar.labels], updated

    def test_no_data(self):
        texts, _ = self.status(None, connection="not_started")
        self.assertEqual(texts, [label(RED, "COM"), label(RED, "Weather"), label(GREY, "Age: --"),
                                 label(GREY, "Updated: --"), label(GREY, "RTDataLogger: N/A"),
                                 label(GREY, "Buffer: N/A")])

    def test_fresh(self):
        texts, updated = self.status(2.2)
        self.assertEqual(texts[0], label(GREEN, "COM"))
        self.assertEqual(texts[1], label(GREEN, "Weather"))
        self.assertEqual(texts[2], label(GREEN, "Age: 2 s"))
        self.assertEqual(texts[3], label(NAVY, f"Updated: {updated.astimezone():%H:%M:%S}"))

    def test_weather_and_age_thresholds(self):
        # (age, weather colour at threshold 10 s, age colour by 5/30 s)
        for age, weather, age_color in ((8, GREEN, AMBER), (12, AMBER, AMBER), (25, AMBER, AMBER),
                                        (29, AMBER, AMBER), (31, RED, RED), (4, GREEN, GREEN)):
            with self.subTest(age=age):
                texts, _ = self.status(age)
                self.assertEqual(texts[1], label(weather, "Weather"))
                self.assertEqual(texts[2], label(age_color, f"Age: {age} s"))

    def test_future_timestamp_clamps_age_to_zero(self):
        texts, _ = self.status(-20)
        self.assertEqual(texts[2], label(GREEN, "Age: 0 s"))

    def test_object_names(self):
        bar = StatusBar(5.0)
        self.assertEqual(bar.objectName(), "operatorStatusBar")
        self.assertEqual({lbl.objectName() for lbl in bar.labels}, {"statusIndicatorLabel"})


class SensorTabsTest(unittest.TestCase):
    def titles(self, tabs):
        return [tabs.tabs.tabText(i) for i in range(tabs.tabs.count())]

    def test_tab_added_only_when_motion_enabled(self):
        disabled = SensorConfig(section="Motion_Source", enabled=False, source_type="file", data_format="TSS1")
        self.assertEqual(SensorTabs(tab_settings(disabled)).pages, [])
        enabled = SensorConfig(section="Motion_Source", source_type="file", data_format="TSS1",
                               freshness_threshold_seconds=45.0)
        tabs = SensorTabs(tab_settings(enabled))
        self.assertEqual(self.titles(tabs), ["Motion"])
        self.assertEqual(tabs.pages[0]._freshness_seconds, 45.0)

    def test_fixed_order_and_enabled_only(self):
        sensors = (SensorConfig(section="AIS_Source", name="ais"),
                   SensorConfig(section="Nav_Source", name="GPS"),
                   SensorConfig(section="Motion_Source"),
                   SensorConfig(section="Current_Source", data_format="AWAC"),
                   SensorConfig(section="Tide", data_format="730D"),
                   SensorConfig(section="DWR", enabled=False),
                   SensorConfig(section="Met_Source", data_format="RMYoung"))
        tabs = SensorTabs(tab_settings(*sensors, head_depth=12.5))
        self.assertEqual(self.titles(tabs), ["Meteorology", "Tide", "Current", "Motion", "Position", "AIS"])
        self.assertEqual(tabs.pages[1].sensor_depth, 12.5)

    def test_dwr_builds_wave_and_tide(self):
        tabs = SensorTabs(tab_settings(SensorConfig(section="DWR", data_format="MidasDWR")))
        self.assertEqual(self.titles(tabs), ["Wave", "Tide"])


class PlaceholderTest(unittest.TestCase):
    def test_strings(self):
        page = PlaceholderSensorPage("Position", ["Latitude", "Longitude", "Heading"])
        self.assertEqual(page.title.text(), "POSITION DATA")
        self.assertEqual(page.message.text(), "Acquisition not implemented for this sensor module.")
        self.assertEqual(page.table.rowCount(), 1)
        self.assertEqual([page.table.horizontalHeaderItem(c).text() for c in range(3)],
                         ["Latitude", "Longitude", "Heading"])
        self.assertEqual([page.table.item(0, c).text() for c in range(3)], ["--"] * 3)
        page.update_snapshot(None)


class FakeRuntime:
    def __init__(self, calls):
        self.model = SharedInputModel()
        self.calls = calls

    def stop(self):
        self.calls.append("runtime")


class FakeWeb:
    def __init__(self, calls):
        self.calls = calls

    address = "http://localhost:8501"

    def stop(self):
        self.calls.append("web")


def window_settings():
    return tab_settings(SensorConfig(section="Met_Source", data_format="RMYoung"))


class WindowTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.urls = []
        self.window = OperatorMainWindow(window_settings(), FakeRuntime(self.calls), FakeWeb(self.calls),
                                         lambda url: self.urls.append(url) or QWidget())

    def test_construction(self):
        w = self.window
        self.assertEqual(w.windowTitle(), "MetRTGen2 Meteorological Data")
        self.assertEqual((w.width(), w.height()), (1500, 950))
        self.assertEqual(w._timer.interval(), 1000)
        self.assertTrue(w._timer.isActive())
        self.assertEqual(w.title.text(), "MetOcean Live Data")
        self.assertEqual(w.title.objectName(), "operatorTitle")
        self.assertIn("QLabel#operatorTitle { color: #FFFFFF; background: #0B2D71;", w.styleSheet())
        dock = w.findChild(QDockWidget)
        self.assertEqual(dock.windowTitle(), "Diagnostic Detail")
        self.assertFalse(dock.isVisibleTo(w))
        self.assertEqual(w.diagnostics.text(), "Raw message: None\n\nTyped weather: None")
        self.assertEqual(w.status_bar.labels[0].text(), label(RED, "COM"))
        w._timer.stop()

    def test_overview_is_first_and_default_tab(self):
        tabs = self.window.sensor_tabs.tabs
        self.assertEqual([tabs.tabText(i) for i in range(tabs.count())], ["Overview", "Weather"])
        self.assertIs(tabs.currentWidget(), self.window.overview)
        self.assertEqual(self.urls, ["http://localhost:8501/#embed", "http://localhost:8501/#embed-weather"])
        self.assertIs(tabs.widget(1), self.window.weather)
        self.assertFalse(any(isinstance(p, pyside_dashboard.MeteorologyPage) for p in self.window.sensor_tabs.pages))
        self.window.overview.update_snapshot(None)
        self.window._timer.stop()

    def test_wave_and_tide_tabs_become_one_web_tab(self):
        urls = []
        win = OperatorMainWindow(tab_settings(SensorConfig(section="Wave_Source", data_format="DWR"),
                                              SensorConfig(section="Tide_Source", data_format="Tide")),
                                 FakeRuntime([]), FakeWeb([]), lambda url: urls.append(url) or QWidget())
        tabs = win.sensor_tabs.tabs
        titles = [tabs.tabText(i) for i in range(tabs.count())]
        self.assertEqual(titles.count("Waves & Tide"), 1)
        self.assertNotIn("Wave", titles)
        self.assertNotIn("Tide", titles)
        self.assertIn("http://localhost:8501/#embed-waves", urls)
        self.assertIs(tabs.widget(titles.index("Waves & Tide")), win.waves)
        win._timer.stop()

    def test_current_tab_becomes_web_tab(self):
        urls = []
        win = OperatorMainWindow(tab_settings(SensorConfig(section="Current_Source", data_format="ADCP")),
                                 FakeRuntime([]), FakeWeb([]), lambda url: urls.append(url) or QWidget())
        tabs = win.sensor_tabs.tabs
        titles = [tabs.tabText(i) for i in range(tabs.count())]
        self.assertEqual(titles.count("Current"), 1)
        self.assertIn("http://localhost:8501/#embed-current", urls)
        self.assertIsInstance(win.current, pyside_dashboard.WebTabPage)
        self.assertIs(tabs.widget(titles.index("Current")), win.current)
        self.assertFalse(any(isinstance(p, pyside_dashboard.CurrentPage) for p in win.sensor_tabs.pages))
        win._timer.stop()

    def test_motion_tab_becomes_web_tab(self):
        urls = []
        win = OperatorMainWindow(tab_settings(SensorConfig(section="Motion_Source", data_format="TSS1")),
                                 FakeRuntime([]), FakeWeb([]), lambda url: urls.append(url) or QWidget())
        tabs = win.sensor_tabs.tabs
        titles = [tabs.tabText(i) for i in range(tabs.count())]
        self.assertEqual(titles.count("Motion"), 1)
        self.assertIn("http://localhost:8501/#embed-motion", urls)
        self.assertIsInstance(win.motion, pyside_dashboard.WebTabPage)
        self.assertIs(tabs.widget(titles.index("Motion")), win.motion)
        self.assertFalse(any(isinstance(p, pyside_dashboard.MotionPage) for p in win.sensor_tabs.pages))
        win._timer.stop()

    def test_overview_zoom_fits_1080p_design(self):
        zoom = pyside_dashboard.OverviewPage.zoom_for
        self.assertEqual(zoom(1920, 1080), 1.0)
        self.assertEqual(zoom(3840, 2160), 1.0)
        self.assertAlmostEqual(zoom(1480, 760), 760 / 1080)
        self.assertEqual(zoom(400, 300), 0.5)

    def test_close_stops_web_before_runtime(self):
        self.window.close()
        self.assertEqual(self.calls, ["web", "runtime"])


class MainTest(unittest.TestCase):
    def test_config_error_exits_with_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.ini"
            bad.write_text("[System]\n")
            with self.assertRaises(SystemExit) as ctx:
                pyside_dashboard.main(bad)
        self.assertTrue(str(ctx.exception.code).startswith("Startup configuration error: "))

    def test_alias(self):
        self.assertIs(pyside_dashboard.launch_operator_dashboard, pyside_dashboard.main)


class RunDashboardTest(unittest.TestCase):
    def test_default_path(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("METRTGEN2_CONFIG", None)
            self.assertEqual(run_dashboard.resolve_config_path(), run_dashboard.DEFAULT_CONFIG_PATH.resolve())
        self.assertEqual(run_dashboard.DEFAULT_CONFIG_PATH,
                         Path(run_dashboard.__file__).resolve().parents[1] / "config" / "metrtgen2.ini")

    def test_env_override(self):
        with mock.patch.dict(os.environ, {"METRTGEN2_CONFIG": "~/x.ini"}):
            self.assertEqual(run_dashboard.resolve_config_path(), (Path.home() / "x.ini").resolve())

    def test_main_launches_resolved_path(self):
        with mock.patch.dict(os.environ, {"METRTGEN2_CONFIG": "/tmp/y.ini"}), \
                mock.patch("pyside_dashboard.main") as launch:
            run_dashboard.main()
        launch.assert_called_once_with(Path("/tmp/y.ini").resolve())


if __name__ == "__main__":
    unittest.main()
