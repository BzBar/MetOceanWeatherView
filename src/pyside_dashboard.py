"""PySide6 operator desktop dashboard: main window, status bar, sensor tabs, launcher (SPEC 6.A, 6.B §1.1)."""
from __future__ import annotations

import math
import os
import sys
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QDockWidget, QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QMainWindow, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from acquisition_runtime import AcquisitionRuntime
from config import PROJECT_ROOT, ConfigurationError, load_settings
from met_widgets import (IndicatorLight, PressureDialWidget, VerticalScaleWidget, WindCompassWidget,
                         WindSpeedDialWidget)
from web_dashboard import LocalWebDashboard

DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "metrtgen2.ini"
HISTORY_LIMIT = 360
SUMMARY_HEADERS = ("AVG TEMP\n°C", "AVG PRESSURE\nhPa", "AVG HUMIDITY\n%", "RAINFALL\n(cum)", "AVG WIND\nSPEED 1",
                   "AVG WIND\nDIR 1", "WIND\nGUST 1", "AVG WIND\nSPEED 2", "AVG WIND\nDIR 2", "WIND\nGUST 2")

STYLESHEET = """
QMainWindow, QWidget { background: #EDEDEE; color: #0B2D71; font-family: Segoe UI; }
QLabel#operatorTitle { color: #FFFFFF; background: #0B2D71; border-bottom: 4px solid #E21836; font-size: 25px; font-weight: 700; padding: 10px; }
QLabel#panelTitle { color: #0B2D71; font-size: 16px; font-weight: 700; }
QFrame#metPanel { background: #FFFFFF; border: 1px solid #DBDCDD; border-radius: 8px; }
QFrame#metPanel QLabel { background: transparent; }
QLabel#panelSubtitle { color: #6B6D6F; font-size: 11px; }
QLabel#summaryTitle { color: #0B2D71; font-size: 14px; font-weight: 600; }
QWidget#operatorStatusBar { background: #FFFFFF; border: 1px solid #DBDCDD; }
QLabel#statusIndicatorLabel { color: #0B2D71; font-size: 12px; font-weight: 700; }
QFrame#waveMetricCard { background: #FFFFFF; border: 1px solid #DBDCDD; border-radius: 4px; }
QLabel#waveMetricTitle { color: #0B2D71; font-size: 11px; font-weight: 700; }
QLabel#waveMetricValue { color: #0B2D71; font-size: 28px; font-weight: 700; }
QLabel#waveMetricUnit { color: #6B6D6F; font-size: 11px; }
QFrame#waveMetricCardCompact { background: #FFFFFF; border: 1px solid #DBDCDD; border-radius: 3px; }
QLabel#waveMetricTitleCompact { color: #6B6D6F; font-size: 9px; font-weight: 700; }
QLabel#waveMetricValueCompact { color: #0B2D71; font-size: 16px; font-weight: 600; }
QLabel#waveMetricUnitCompact { color: #6B6D6F; font-size: 9px; }
QLabel#waveUnavailable, QLabel#waveTrendPlaceholder { color: #6B6D6F; font-size: 13px; }
QWidget#waveRose { border: 1px solid #DBDCDD; }
QTableWidget { background: #FFFFFF; gridline-color: #DBDCDD; selection-background-color: #009DD9; selection-color: #0B2D71; }
QHeaderView::section { background: #0B2D71; color: #FFFFFF; padding: 5px; border: 0; font-weight: 600; }
QDockWidget::title { background: #DBDCDD; padding: 6px; }
QTabBar::tab { background: #DBDCDD; color: #0B2D71; padding: 8px 18px; border: 0; margin-right: 2px; }
QTabBar::tab:selected { background: #FFFFFF; color: #0B2D71; border-bottom: 3px solid #E21836; font-weight: 700; }
"""

GREEN, AMBER, RED, MUTED, NAVY = "#769231", "#FAAB18", "#E21836", "#6B6D6F", "#0B2D71"


def _titled_panel(title: str, subtitle: str = "") -> tuple[QFrame, QVBoxLayout]:
    panel = QFrame()
    panel.setObjectName("metPanel")
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(12, 10, 12, 12)
    layout.setSpacing(6)
    heading = QLabel(title)
    heading.setObjectName("panelTitle")
    heading.setAlignment(Qt.AlignCenter)
    layout.addWidget(heading)
    if subtitle:
        sub = QLabel(subtitle)
        sub.setObjectName("panelSubtitle")
        sub.setAlignment(Qt.AlignCenter)
        layout.addWidget(sub)
    return panel, layout


def _place_grid(grid, widgets, columns: int) -> None:
    while grid.count():
        grid.takeAt(0)
    for index, widget in enumerate(widgets):
        grid.addWidget(widget, index // columns, index % columns)
    for column in range(4):
        grid.setColumnStretch(column, 1 if column < columns else 0)


class StatusBar(QWidget):
    def __init__(self, freshness_threshold_seconds: float, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("operatorStatusBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._threshold = freshness_threshold_seconds
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 1, 8, 1)
        layout.setSpacing(14)
        self.labels = []
        for _ in range(6):
            lbl = QLabel()
            lbl.setObjectName("statusIndicatorLabel")
            layout.addWidget(lbl)
            self.labels.append(lbl)
        layout.addStretch()
        self._set(4, MUTED, "RTDataLogger: N/A")
        self._set(5, MUTED, "Buffer: N/A")

    def _set(self, index: int, color: str, text: str) -> None:
        self.labels[index].setText(f'<span style="color:{color}">●</span> {text}')

    def update_status(self, snapshot) -> None:
        updated = snapshot.last_weather_update_utc
        age = None if updated is None else max(0.0, (datetime.now(timezone.utc) - updated).total_seconds())
        threshold = self._threshold
        self._set(0, GREEN if snapshot.connection_status == "connected" else RED, "COM")
        if age is None or age > 3 * threshold:
            weather = RED
        elif age > threshold:
            weather = AMBER
        else:
            weather = GREEN
        self._set(1, weather, "Weather")
        if age is None:
            self._set(2, MUTED, "Age: --")
        else:
            self._set(2, GREEN if age <= 5 else AMBER if age <= 30 else RED, f"Age: {age:.0f} s")
        if updated is None:
            self._set(3, MUTED, "Updated: --")
        else:
            self._set(3, NAVY, f"Updated: {updated.astimezone():%H:%M:%S}")


class _StubPage(QWidget):
    """shortcut: placeholder body, replaced by the real page in T16-T19."""

    def __init__(self, name: str):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(name), alignment=Qt.AlignCenter)

    def update_snapshot(self, snapshot) -> None:
        pass


class AnemometerPanel(QWidget):
    def __init__(self, title: str, location: str, reference: str):
        super().__init__()
        panel, layout = _titled_panel(title, location)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(panel)
        self.compass = WindCompassWidget(reference)
        self.speed = WindSpeedDialWidget()
        self.sensor_time = QLabel("Sensor time: --")
        self.sensor_time.setObjectName("panelSubtitle")
        self.sensor_time.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.compass, 3)
        layout.addWidget(self.speed, 2)
        layout.addWidget(self.sensor_time)

    def update_weather(self, speed, direction, gust, observed_at, fresh: bool) -> None:
        self.compass.set_value(direction, fresh)
        self.speed.set_values(speed, gust, fresh)
        self.sensor_time.setText(f"Sensor time: {observed_at.strftime('%H:%M:%S')}")


class WeatherStationPanel(QWidget):
    def __init__(self):
        super().__init__()
        panel, layout = _titled_panel("WEATHER STATION", "Pressure / Temperature / Humidity")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(panel)
        self.pressure = PressureDialWidget()
        self.temperature = VerticalScaleWidget("TEMPERATURE", "°C", 0, 50, 10, ("#E5601F", "#E21836"), bulb=True)
        self.humidity = VerticalScaleWidget("REL. HUMIDITY", "%", 0, 100, 20, ("#009DD9", "#0066B2"), bulb=False)
        scales = QHBoxLayout()
        scales.addWidget(self.temperature)
        scales.addWidget(self.humidity)
        layout.addWidget(self.pressure, 3)
        layout.addLayout(scales, 3)

    def update_weather(self, weather, fresh: bool) -> None:
        self.pressure.set_value(weather.pressure, fresh)
        self.temperature.set_value(weather.temperature, fresh)
        self.humidity.set_value(weather.humidity, fresh)


def _mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def _circular_mean(values):
    values = [math.radians(v) for v in values if v is not None]
    if not values:
        return None
    return math.degrees(math.atan2(sum(map(math.sin, values)), sum(map(math.cos, values)))) % 360


def _max(values):
    values = [v for v in values if v is not None]
    return max(values) if values else None


class MeteorologyPage(QWidget):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.history = deque(maxlen=HISTORY_LIMIT)
        self._last_key = None
        self._last_version = None
        reference = settings.wind_sensor.wind_direction_reference
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(12)
        self.starboard = AnemometerPanel("ANEMOMETER 1", settings.wind_sensor_names.wind_sensor_1_label, reference)
        self.port = AnemometerPanel("ANEMOMETER 2", settings.wind_sensor_names.wind_sensor_2_label, reference)
        self.weather_station = WeatherStationPanel()
        for panel in (self.starboard, self.port, self.weather_station):
            top.addWidget(panel, 1)
        layout.addLayout(top, 1)
        header = QHBoxLayout()
        self.summary_title = QLabel("Rolling Summary: waiting for data")
        self.summary_title.setObjectName("summaryTitle")
        self.port_timeout = IndicatorLight("Port Timeout")
        self.logging = IndicatorLight("Logging: N/A")
        header.addWidget(self.summary_title)
        header.addStretch()
        header.addWidget(self.port_timeout)
        header.addWidget(self.logging)
        layout.addLayout(header)
        self.summary = QTableWidget(1, 10)
        self.summary.setHorizontalHeaderLabels(list(SUMMARY_HEADERS))
        self.summary.setFixedHeight(88)
        self.summary.verticalHeader().setVisible(False)
        self.summary.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.summary.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.summary)

    def update_snapshot(self, snapshot) -> None:
        updated = snapshot.last_weather_update_utc
        fresh = updated is not None and (datetime.now(timezone.utc) - updated).total_seconds() <= \
            self.settings.sensor.freshness_threshold_seconds
        self.port_timeout.set_state("#DBDCDD" if fresh else RED)
        weather = snapshot.weather
        if weather is None:
            return
        key = (weather.version, fresh)
        if key == self._last_key:
            return
        self._last_key = key
        self.starboard.update_weather(weather.wind_speed_1, weather.wind_direction_1, weather.wind_gust_1,
                                      weather.observed_at, fresh)
        self.port.update_weather(weather.wind_speed_2, weather.wind_direction_2, weather.wind_gust_2,
                                 weather.observed_at, fresh)
        self.weather_station.update_weather(weather, fresh)
        if weather.version != self._last_version:
            self._last_version = weather.version
            self.history.append(weather)
            self._update_summary()

    def _update_summary(self) -> None:
        h = self.history
        last = h[-1]
        values = (_mean(w.temperature for w in h), _mean(w.pressure for w in h), _mean(w.humidity for w in h),
                  last.rainfall,
                  _mean(w.wind_speed_1 for w in h), _circular_mean(w.wind_direction_1 for w in h),
                  _max(w.wind_gust_1 for w in h),
                  _mean(w.wind_speed_2 for w in h), _circular_mean(w.wind_direction_2 for w in h),
                  _max(w.wind_gust_2 for w in h))
        for column, value in enumerate(values):
            item = QTableWidgetItem("--" if value is None else f"{value:.1f}")
            item.setTextAlignment(Qt.AlignCenter)
            self.summary.setItem(0, column, item)
        self.summary_title.setText(
            f"Rolling Summary ({len(h)} samples) at {last.observed_at.strftime('%H:%M:%S %d-%b-%Y')}")


class WavePage(_StubPage):
    def __init__(self):
        super().__init__("Wave")


class TidePage(_StubPage):
    def __init__(self, sensor_depth: Optional[float]):
        super().__init__("Tide")
        self.sensor_depth = sensor_depth


class CurrentPage(_StubPage):
    def __init__(self):
        super().__init__("Current")


class MotionPage(_StubPage):
    def __init__(self, freshness_seconds: float = 60.0):
        super().__init__("Motion")
        self._freshness_seconds = freshness_seconds


class PlaceholderSensorPage(QWidget):
    def __init__(self, name: str, fields: list[str]):
        super().__init__()
        layout = QVBoxLayout(self)
        self.title = QLabel(f"{name.upper()} DATA")
        self.title.setObjectName("panelTitle")
        self.title.setAlignment(Qt.AlignCenter)
        self.message = QLabel("Acquisition not implemented for this sensor module.")
        self.message.setAlignment(Qt.AlignCenter)
        self.table = QTableWidget(1, len(fields))
        self.table.setHorizontalHeaderLabels(fields)
        for column in range(len(fields)):
            self.table.setItem(0, column, QTableWidgetItem("--"))
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.title)
        layout.addWidget(self.message)
        layout.addWidget(self.table)
        layout.addStretch()

    def update_snapshot(self, snapshot) -> None:
        pass


class SensorTabs(QWidget):
    def __init__(self, settings, parent: Optional[QWidget] = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        enabled = [s for s in settings.sensors if s.enabled]
        identities = [f"{s.section} {s.name} {s.model} {s.protocol} {s.data_format or ''}".lower() for s in enabled]
        motion = next((s for s in enabled if s.section.casefold() == "motion_source"), None)
        definitions = (
            ("Meteorology", ("rmyoung", "meteorology", "metsensor", "weather"), lambda: MeteorologyPage(settings)),
            ("Wave", ("wave", "dwr", "tidewave"), WavePage),
            ("Tide", ("tide", "tidewave", "dwr"), lambda: TidePage(settings.tide_wave.head_depth)),
            ("Current", ("current", "adcp"), CurrentPage),
            ("Motion", ("motion_source",), lambda: MotionPage(motion.freshness_threshold_seconds)),
            ("Position", ("position", "gps", "navigation"),
             lambda: PlaceholderSensorPage("Position", ["Latitude", "Longitude", "Heading"])),
            ("AIS", ("ais",), lambda: PlaceholderSensorPage("AIS", ["Vessel Count", "Recent Targets", "AIS Status"])),
        )
        self.pages = []
        for title, markers, factory in definitions:
            if any(marker in identity for identity in identities for marker in markers):
                page = factory()
                self.pages.append(page)
                self.tabs.addTab(page, title)

    def update_snapshot(self, snapshot) -> None:
        for page in self.pages:
            page.update_snapshot(snapshot)


class OperatorMainWindow(QMainWindow):
    def __init__(self, settings, runtime, web_dashboard):
        super().__init__()
        self.settings = settings
        self.runtime = runtime
        self.web_dashboard = web_dashboard
        self.setWindowTitle("MetRTGen2 Meteorological Data")
        self.resize(1500, 950)
        self.setStyleSheet(STYLESHEET)

        central = QWidget()
        layout = QVBoxLayout(central)
        self.title = QLabel("METEOROLOGICAL DATA  |  Marine Operations Weather Monitoring")
        self.title.setObjectName("operatorTitle")
        self.title.setAlignment(Qt.AlignCenter)
        self.status_bar = StatusBar(settings.sensor.freshness_threshold_seconds)
        self.sensor_tabs = SensorTabs(settings)
        layout.addWidget(self.title)
        layout.addWidget(self.status_bar)
        layout.addWidget(self.sensor_tabs, 1)
        self.setCentralWidget(central)

        self.diagnostics = QLabel()
        self.diagnostics.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.diagnostics.setWordWrap(True)
        dock = QDockWidget("Diagnostic Detail", self)
        dock.setWidget(self.diagnostics)
        self.addDockWidget(Qt.BottomDockWidgetArea, dock)
        dock.setVisible(False)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._refresh)
        self._timer.start()
        self._refresh()

    def _refresh(self) -> None:
        snapshot = self.runtime.model.snapshot()
        self.status_bar.update_status(snapshot)
        self.sensor_tabs.update_snapshot(snapshot)
        self.diagnostics.setText(f"Raw message: {snapshot.latest_raw_message}\n\nTyped weather: {snapshot.weather}")

    def closeEvent(self, event) -> None:
        self.web_dashboard.stop()
        self.runtime.stop()
        event.accept()


def main(config_path=None) -> None:
    path = config_path or os.environ.get("METRTGEN2_CONFIG") or DEFAULT_CONFIG_PATH
    try:
        settings = load_settings(Path(path))
    except ConfigurationError as error:
        raise SystemExit(f"Startup configuration error: {error}") from error
    runtime = AcquisitionRuntime(settings)
    runtime.start()
    web_bind_address = os.environ.get("METRTGEN2_WEB_BIND_ADDRESS", "0.0.0.0")
    web_port = int(os.environ.get("METRTGEN2_WEB_PORT", settings.dashboard.port))
    motion_sensor = next((s for s in settings.sensors if s.section.casefold() == "motion_source"), None)
    motion_freshness = motion_sensor.freshness_threshold_seconds if motion_sensor else 60.0
    web_dashboard = LocalWebDashboard(runtime.model, web_bind_address, web_port,
                                      settings.tide_wave.head_depth, motion_freshness)
    web_dashboard.start()
    app = QApplication(sys.argv)
    window = OperatorMainWindow(settings, runtime, web_dashboard)
    window.show()
    raise SystemExit(app.exec())


launch_operator_dashboard = main
