"""Desktop Meteorology page and met_widgets (SPEC 6.A §6, §11, §14)."""
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from PySide6.QtWidgets import QApplication, QLabel

from config import WindSensorConfig, WindSensorNames
from met_widgets import (IndicatorLight, PressureDialWidget, VerticalScaleWidget, WindCompassWidget, wind_pointer,
                         WindSpeedDialWidget, _value_color)
from pyside_dashboard import HISTORY_LIMIT, MeteorologyPage
from weather_snapshot import WeatherSnapshot

APP = QApplication.instance() or QApplication([])

GREEN, AMBER, RED, NEUTRAL = "#769231", "#FAAB18", "#E21836", "#DBDCDD"
HEADERS = ["AVG TEMP\n°C", "AVG PRESSURE\nhPa", "AVG HUMIDITY\n%", "RAINFALL\n(cum)", "AVG WIND\nSPEED 1",
           "AVG WIND\nDIR 1", "WIND\nGUST 1", "AVG WIND\nSPEED 2", "AVG WIND\nDIR 2", "WIND\nGUST 2"]


def settings(reference="TRUE"):
    return SimpleNamespace(sensor=SimpleNamespace(freshness_threshold_seconds=10.0),
                           wind_sensor_names=WindSensorNames("Bow", "Stern"),
                           wind_sensor=WindSensorConfig(wind_direction_reference=reference))


def weather(version, **values):
    fields = dict(wind_speed_1=None, wind_direction_1=None, wind_gust_1=None, wind_speed_2=None,
                  wind_direction_2=None, wind_gust_2=None, temperature=None, humidity=None, pressure=None,
                  rainfall=None)
    fields.update(values)
    return WeatherSnapshot(observed_at=datetime(2026, 12, 6, 12, 0, version), version=version, raw_message="",
                           **fields)


def snap(w, age=1.0):
    updated = None if age is None else datetime.now(timezone.utc) - timedelta(seconds=age)
    return SimpleNamespace(weather=w, last_weather_update_utc=updated)


def row(page):
    return [page.summary.item(0, c).text() for c in range(10)]


class SummaryTest(unittest.TestCase):
    def test_headers_and_initial_state(self):
        page = MeteorologyPage(settings())
        self.assertEqual(HISTORY_LIMIT, 360)
        self.assertEqual([page.summary.horizontalHeaderItem(c).text() for c in range(10)], HEADERS)
        self.assertEqual(page.summary_title.text(), "Rolling Summary: waiting for data")
        self.assertEqual(page.summary.height(), 88)

    def test_means_last_rain_circular_dir_max_gust(self):
        page = MeteorologyPage(settings())
        page.update_snapshot(snap(weather(1, temperature=20.0, pressure=1010.0, humidity=60.0, rainfall=1.0,
                                          wind_speed_1=10.0, wind_direction_1=350.0, wind_gust_1=15.0)))
        page.update_snapshot(snap(weather(2, temperature=22.0, pressure=1012.0, humidity=None, rainfall=2.5,
                                          wind_speed_1=12.0, wind_direction_1=30.0, wind_gust_1=14.0)))
        self.assertEqual(row(page), ["21.0", "1011.0", "60.0", "2.5", "11.0", "10.0", "15.0", "--", "--", "--"])
        self.assertEqual(page.summary_title.text(), "Rolling Summary (2 samples) at 12:00:02 06-Dec-2026")

    def test_history_capped(self):
        page = MeteorologyPage(settings())
        for version in range(1, HISTORY_LIMIT + 6):
            page.update_snapshot(snap(weather(version % 60, temperature=float(version))))
        self.assertEqual(len(page.history), 360)
        self.assertTrue(page.summary_title.text().startswith("Rolling Summary (360 samples) at "))


class BehaviourTest(unittest.TestCase):
    def test_labels_from_config(self):
        page = MeteorologyPage(settings("RELATIVE"))
        subtitles = {lbl.text() for lbl in page.findChildren(QLabel) if lbl.objectName() == "panelSubtitle"}
        self.assertTrue({"Bow", "Stern", "Pressure / Temperature / Humidity", "Sensor time: --"} <= subtitles)
        self.assertEqual(page.starboard.compass.caption, "Wind Direction (from) · relative")
        self.assertEqual(WindCompassWidget("").caption, "Wind Direction (from)")

    def test_fresh_values_and_sensor_time(self):
        page = MeteorologyPage(settings())
        page.update_snapshot(snap(weather(1, wind_speed_1=8.84, wind_direction_1=264.9, wind_gust_1=11.0,
                                          pressure=1018.5235, temperature=21.25, humidity=55.0)))
        a = page.starboard
        self.assertEqual(a.sensor_time.text(), "Sensor time: 12:00:01")
        self.assertEqual((a.compass.text, a.compass.color), ("265°", GREEN))
        self.assertEqual(a.speed.texts, ("Speed 8.8 kts", "Gust 11.0 kts"))
        self.assertEqual(page.weather_station.pressure.text, "1018.5 hPa")
        self.assertEqual(page.weather_station.temperature.text, "21.2 °C")
        self.assertEqual(page.weather_station.humidity.text, "55.0 %")
        self.assertEqual(page.port_timeout.color, NEUTRAL)

    def test_stale_keeps_value_and_turns_amber(self):
        page = MeteorologyPage(settings())
        page.update_snapshot(snap(weather(1, wind_direction_1=90.0, pressure=1000.0), age=20))
        self.assertEqual(page.starboard.compass.value, 90.0)
        self.assertEqual(page.starboard.compass.text, "90°")
        self.assertEqual(page.starboard.compass.color, AMBER)
        self.assertEqual(page.weather_station.pressure.color, AMBER)
        self.assertEqual(page.port_timeout.color, RED)
        self.assertEqual(page.port_timeout.label, "Port Timeout")
        self.assertEqual(page.logging.color, NEUTRAL)
        self.assertEqual(page.logging.label, "Logging: N/A")
        self.assertEqual(_value_color(True, "#E5601F"), "#E5601F")
        self.assertEqual(_value_color(False, "#E5601F"), AMBER)

    def test_none_values_show_dashes(self):
        page = MeteorologyPage(settings())
        page.update_snapshot(snap(weather(1)))
        self.assertEqual(page.starboard.compass.text, "--")
        self.assertEqual(page.starboard.speed.texts, ("--", "--"))
        self.assertEqual(page.weather_station.pressure.text, "--")
        self.assertEqual(page.weather_station.humidity.text, "--")
        self.assertEqual(row(page), ["--"] * 10)

    def test_no_weather_sets_led_only(self):
        page = MeteorologyPage(settings())
        page.update_snapshot(snap(None, age=None))
        self.assertEqual(page.port_timeout.color, RED)
        self.assertEqual(page.summary_title.text(), "Rolling Summary: waiting for data")
        self.assertEqual(page.starboard.sensor_time.text(), "Sensor time: --")

    def test_dedupe_on_version_and_fresh(self):
        page = MeteorologyPage(settings())
        page.update_snapshot(snap(weather(1, wind_direction_1=10.0)))
        page.update_snapshot(snap(weather(1, wind_direction_1=99.0)))  # same (version, fresh): skipped
        self.assertEqual(page.starboard.compass.value, 10.0)
        page.update_snapshot(snap(weather(1, wind_direction_1=99.0), age=20))  # fresh flipped: redraw, no append
        self.assertEqual(page.starboard.compass.value, 99.0)
        self.assertEqual(page.starboard.compass.color, AMBER)
        self.assertEqual(len(page.history), 1)
        page.update_snapshot(snap(weather(2, wind_direction_1=20.0), age=20))
        self.assertEqual(len(page.history), 2)


class PaintTest(unittest.TestCase):
    def test_widgets_and_page_grab(self):
        page = MeteorologyPage(settings())
        page.update_snapshot(snap(weather(1, wind_speed_1=8.8, wind_direction_1=264.9, wind_gust_1=11.0,
                                          wind_speed_2=7.1, wind_direction_2=250.0, wind_gust_2=9.4,
                                          pressure=1018.5235, temperature=21.3, humidity=55.0, rainfall=0.0)))
        page.resize(1400, 850)
        self.assertFalse(page.grab().isNull())
        for widget in (WindCompassWidget("TRUE"), WindSpeedDialWidget(), PressureDialWidget(),
                       VerticalScaleWidget("TEMPERATURE", "°C", 0, 50, 10, ("#E5601F", "#E21836"), bulb=True),
                       IndicatorLight("Port Timeout")):
            self.assertFalse(widget.grab().isNull())
        self.assertEqual(WindCompassWidget("").minimumSize().toTuple(), (220, 240))
        self.assertEqual(WindSpeedDialWidget().minimumSize().toTuple(), (220, 190))
        self.assertEqual(PressureDialWidget().minimumSize().toTuple(), (230, 230))



class WindPointerTest(unittest.TestCase):
    def test_from_bearing_east(self):
        from PySide6.QtCore import QPointF
        c = QPointF(100, 100)
        shape = wind_pointer(c, 90, 90.0)
        self.assertTrue(all(p.x() > 130 for p in shape["head"]))  # arrowhead east of the centre
        self.assertTrue(all(p.x() > 180 for p in shape["marker"]))
        self.assertLess(shape["tail"].x(), 100)
        tip = shape["head"][0].x() - 100
        tail = 100 - shape["tail"].x()
        self.assertLess(tail, tip / 4)

    def test_paint_smoke(self):
        from PySide6.QtGui import QImage
        w = WindCompassWidget("Relative")
        w.resize(260, 300)
        w.set_value(45.0, True)
        img = QImage(w.size(), QImage.Format_ARGB32)
        w.render(img)
        w.set_value(None, False)
        w.render(img)

if __name__ == "__main__":
    unittest.main()
