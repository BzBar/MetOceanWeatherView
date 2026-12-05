"""PySide6 operator desktop dashboard: main window, status bar, sensor tabs, launcher (SPEC 6.A, 6.B §1.1)."""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QDockWidget, QFrame, QHBoxLayout, QLabel, QMainWindow,
                               QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from acquisition_runtime import AcquisitionRuntime
from config import PROJECT_ROOT, ConfigurationError, load_settings
from web_dashboard import LocalWebDashboard

DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "metrtgen2.ini"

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


class MeteorologyPage(_StubPage):
    def __init__(self, settings):
        super().__init__("Meteorology")
        self.settings = settings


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
