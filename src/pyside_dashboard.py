"""PySide6 operator desktop dashboard: main window, status bar, sensor tabs, launcher (SPEC 6.A, 6.B §1.1)."""
from __future__ import annotations

import math
import os
import sys
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QCoreApplication, QPointF, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QDockWidget, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QMainWindow, QPushButton, QScrollArea, QSizePolicy, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from acquisition_runtime import AcquisitionRuntime
from demo_seed import seed as seed_demo_history
from config import PROJECT_ROOT, ConfigurationError, load_settings
from current_widgets import (LEVEL_COLORS, LEVELS, CurrentProfileWidget, CurrentRoseWidget, CurrentTrendWidget,
                             depth_axis_max, history_series, speed_axis_max)
from met_widgets import (IndicatorLight, PressureDialWidget, VerticalScaleWidget, WindCompassWidget,
                         WindSpeedDialWidget, _begin, _point)
from motion_view import motion_view
from pyside_widgets import (MARINE_BORDER, ClinometerWidget, HeaveTankWidget, NeedleGaugeWidget,
                            ScaledThermometerWidget, WaterLevelGaugeWidget)
from wave_tide import TIDE_PARAMETER_DEFINITIONS, WAVE_PARAMETER_DEFINITIONS, derive_current_vector, display_unit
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


def _first_value(record, aliases):
    """First alias with a non-None value -> (value, field name); (None, None) when absent."""
    for alias in aliases:
        value = record.value(alias)
        if value is not None:
            return value, alias
    return None, None


def _find_record_field(record, aliases):
    names = {alias.casefold() for alias in aliases}
    return next((f for f in record.fields if f.name.casefold() in names), None)


def _scroll_page(page: QWidget, spacing: int) -> QVBoxLayout:
    outer = QVBoxLayout(page)
    outer.setContentsMargins(0, 0, 0, 0)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    content = QWidget()
    layout = QVBoxLayout(content)
    layout.setContentsMargins(12, 10, 12, 12)
    layout.setSpacing(spacing)
    scroll.setWidget(content)
    outer.addWidget(scroll)
    page._content = content
    return layout


HS_ALIASES, HMAX_ALIASES, TP_ALIASES = ("SigWaveHeight", "Hs"), ("MaxWaveHeight", "Hmax"), ("SpecPeakPeriod", "Tp")
HS_COLOR, HMAX_COLOR = "#009DD9", "#FAAB18"


class WaveMetricCard(QFrame):
    def __init__(self, title: str, unit: str, compact: bool = False):
        super().__init__()
        suffix = "Compact" if compact else ""
        self.setObjectName("waveMetricCard" + suffix)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(11, 8, 11, 8)
        self.title = QLabel(title.upper())
        self.title.setWordWrap(True)
        self.value = QLabel("--")
        self.unit = QLabel(unit)
        for label, name in ((self.title, "waveMetricTitle"), (self.value, "waveMetricValue"),
                            (self.unit, "waveMetricUnit")):
            label.setObjectName(name + suffix)
            layout.addWidget(label)

    def set_value(self, value: Optional[float], unit: Optional[str]) -> None:
        self.value.setText("N/A" if value is None else f"{value:.3f}".rstrip("0").rstrip("."))
        self.unit.setText(unit or "source unit unavailable")


class DirectionalRoseWidget(QWidget):
    """Wave mode: latest (PeakDirection, Hs, Hmax), direction FROM. Current mode: (direction, kts, None), TOWARDS."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("directionalRose")
        self.setMinimumHeight(180)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.mode = "wave"
        self.samples: list = []
        self.unit = ""
        self._scale_max = 1.0

    @staticmethod
    def _nice_ceiling(value: float) -> float:
        if value <= 0:
            return 1.0
        base = 10 ** math.floor(math.log10(value))
        return next(m * base for m in (1, 2, 2.5, 5, 10) if m * base >= value)

    def set_wave_records(self, records) -> None:
        self.mode = "wave"
        self.samples = [(r.value("PeakDirection"), _first_value(r, HS_ALIASES)[0], _first_value(r, HMAX_ALIASES)[0])
                        for r in records]
        if records:
            self.unit = display_unit(records[-1], _first_value(records[-1], HS_ALIASES)[1] or "SigWaveHeight") or ""
        heights = [v for s in self.samples for v in s[1:] if v is not None]
        self._scale_max = self._nice_ceiling(max(heights, default=0.0))
        self.update()

    def set_current_records(self, records) -> None:
        self.mode = "current"
        self.samples = []
        for record in records:
            vector = derive_current_vector(record)
            self.samples.append((None, None, None) if vector is None else
                                (vector["direction"], vector["speed"], None))
        self.unit = "kts"
        self._scale_max = self._nice_ceiling(max((s[1] for s in self.samples if s[1] is not None), default=0.0))
        self.update()

    def _text(self, name: str, value: Optional[float], unit: str) -> str:
        return f"{name}  N/A" if value is None else f"{name}  {value:.3f} {unit}"

    def paintEvent(self, event) -> None:
        painter = _begin(self)
        w, h = self.width(), self.height()
        center = QPointF(w / 2, h / 2)
        radius = max(18.0, min(w, h) * 0.30)
        # Only the latest sample is drawn (mimics LabVIEW sub_DrawWaveVector).
        latest = self.samples[-1] if self.samples else (None, None, None)
        direction, first, second = latest
        if direction is None or first is None:
            if self.mode == "current":
                self._center_text(painter, "CURRENT VECTOR N/A\nSpeed/direction fields absent", 13)
            elif first is not None or second is not None:
                self._bars(painter, center, radius, first, second)
            else:
                self._center_text(painter, "No Wave height or direction available", 13)
            painter.end()
            return
        painter.setPen(QPen(QColor(MARINE_BORDER), 1))
        painter.setBrush(Qt.NoBrush)
        for ring in (1.0, 0.66, 0.33):
            painter.drawEllipse(center, radius * ring, radius * ring)
        for degree in range(0, 360, 45):
            painter.drawLine(center, _point(center, math.radians(degree - 90), radius))
        painter.setPen(QColor(MUTED))
        painter.setFont(QFont("Segoe UI", 8))
        for index, name in enumerate(("N", "NE", "E", "SE", "S", "SW", "W", "NW")):
            p = _point(center, math.radians(index * 45 - 90), radius + 17)
            painter.drawText(QRectF(p.x() - 14, p.y() - 8, 28, 16), Qt.AlignCenter, name)
        for ring in (0.33, 0.66, 1.0):
            painter.drawText(QPointF(center.x() + 3, center.y() - radius * ring - 2),
                             f"{self._scale_max * ring:.2f}")
        if self.mode == "wave":
            # Hmax first so the shorter Hs wedge stays visible on top.
            for value, color, offset in ((second, HMAX_COLOR, 2), (first, HS_COLOR, -2)):
                if value is not None:
                    self._wedge(painter, center, radius, direction + offset, value, color)
            heading = f"From {direction:.1f}°"
            keys = ((HS_COLOR, self._text("Hs", first, self.unit)), (HMAX_COLOR, self._text("Hmax", second, self.unit)))
        else:
            self._arrow(painter, center, radius * min(1.0, max(0.0, first / self._scale_max)), direction)
            heading = f"Towards {direction:.1f}°"
            keys = ((HS_COLOR, self._text("Speed", first, "kts")),)
        painter.setFont(QFont("Segoe UI", 9))
        painter.setPen(QColor(NAVY))
        painter.drawText(QPointF(10, 18), heading)
        y = 34
        for color, text in keys:
            painter.fillRect(QRectF(10, y - 9, 12, 10), QColor(color))
            painter.setPen(QColor(NAVY))
            painter.drawText(QPointF(28, y), text)
            y += 16
        painter.setPen(QColor(MUTED))
        painter.drawText(QPointF(10, y), f"Ring scale 0 - {self._scale_max:g}")
        painter.end()

    def _center_text(self, painter: QPainter, text: str, size: int) -> None:
        painter.setPen(QColor(MUTED))
        painter.setFont(QFont("Segoe UI", size, QFont.DemiBold))
        painter.drawText(self.rect(), Qt.AlignCenter, text)

    def _wedge(self, painter, center, radius, direction, value, color) -> None:
        length = radius * min(1.0, max(0.0, value / self._scale_max))
        path = QPainterPath(center)
        path.lineTo(_point(center, math.radians(direction - 5 - 90), length))
        path.lineTo(_point(center, math.radians(direction + 5 - 90), length))
        path.closeSubpath()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(color))
        painter.drawPath(path)

    def _arrow(self, painter, center, end_radius, direction) -> None:
        angle = math.radians(direction - 90)
        tip = _point(center, angle, end_radius)
        painter.setPen(QPen(QColor(HS_COLOR), 5, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(center, tip)
        head = min(16.0, max(8.0, 0.22 * end_radius))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(HS_COLOR))
        painter.drawPolygon(QPolygonF([tip, _point(tip, angle + math.radians(150), head),
                                       _point(tip, angle - math.radians(150), head)]))

    def _bars(self, painter, center, radius, hs, hmax) -> None:
        width = radius * 1.25
        top = max(v for v in (hs, hmax) if v is not None)
        left = center.x() - width / 2
        painter.setFont(QFont("Segoe UI", 11, QFont.DemiBold))
        for name, value, color, y in (("Hs", hs, HS_COLOR, center.y() - 27), ("Hmax", hmax, HMAX_COLOR, center.y() + 22)):
            painter.setPen(QColor(color))
            painter.drawText(QPointF(left, y - 6), self._text(name, value, self.unit))
            if value is not None and top > 0:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(color))
                painter.drawRoundedRect(QRectF(left, y, width * max(0.0, value) / top, 9), 4.5, 4.5)
        painter.setPen(QColor(MUTED))
        painter.drawText(QRectF(0, center.y() + 44, self.width(), 20), Qt.AlignCenter, "NO WAVE DIRECTION FROM SOURCE")


class WaveTrendWidget(QWidget):
    SERIES = (("Significant Wave Height (Hs)", HS_ALIASES, HS_COLOR),
              ("Maximum Wave Height (Hmax)", HMAX_ALIASES, HMAX_COLOR),
              ("Spectral Peak Period (Tp)", TP_ALIASES, GREEN))

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMinimumHeight(330)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.MinimumExpanding)
        self.records: list = []

    def set_records(self, records) -> None:
        self.records = list(records)[-HISTORY_LIMIT:]
        self.update()

    def paintEvent(self, event) -> None:
        painter = _begin(self)
        w, row_h = self.width(), self.height() // 3
        for index, (label, aliases, color) in enumerate(self.SERIES):
            top = index * row_h
            points = []
            unit = ""
            for record in self.records:
                value, name = _first_value(record, aliases)
                if value is not None:
                    points.append((record.received_at.timestamp(), value))
                    unit = display_unit(record, name) or ""
            painter.setPen(QColor(NAVY))
            painter.setFont(QFont("Segoe UI", 10, QFont.DemiBold))
            painter.drawText(QPointF(70, top + 15), f"{label}  {unit}")
            if len(points) < 2:
                painter.setPen(QColor(MUTED))
                painter.drawText(QPointF(70, top + 40), "Waiting for samples")
                continue
            plot = QRectF(70, top + 24, w - 14 - 70, row_h - 22 - 24)
            t0, t1 = points[0][0], points[-1][0]
            low, high = min(p[1] for p in points), max(p[1] for p in points)
            if high == low:
                low, high = low - 0.5, high + 0.5
            painter.setFont(QFont("Segoe UI", 8))
            for fraction in (0.0, 0.5, 1.0):
                y = plot.bottom() - fraction * plot.height()
                painter.setPen(QPen(QColor("#DBDCDD"), 1, Qt.DashLine))
                painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
                painter.setPen(QColor(MUTED))
                painter.drawText(QRectF(0, y - 8, 64, 16), Qt.AlignRight | Qt.AlignVCenter,
                                 f"{low + fraction * (high - low):.2f}")
            painter.setPen(QPen(QColor("#DBDCDD"), 1))
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(plot)
            painter.setPen(QColor(MUTED))
            for fraction, align in ((0.0, Qt.AlignLeft), (0.5, Qt.AlignHCenter), (1.0, Qt.AlignRight)):
                stamp = datetime.fromtimestamp(t0 + fraction * (t1 - t0), timezone.utc)
                x = plot.left() + fraction * plot.width()
                painter.drawText(QRectF(x - 60 * (fraction * 2), plot.bottom() + 2, 120, 16), align,
                                 stamp.strftime("%H:%M:%S"))
            span = (t1 - t0) or 1.0
            polyline = QPolygonF([QPointF(plot.left() + (t - t0) / span * plot.width(),
                                          plot.bottom() - (v - low) / (high - low) * plot.height())
                                  for t, v in points])
            painter.setPen(QPen(QColor(color), 2))
            painter.drawPolyline(polyline)
        painter.end()


class WavePage(QWidget):
    """Experimental fixture-backed Wave view; values retain source units"""

    def __init__(self):
        super().__init__()
        layout = _scroll_page(self, 9)
        panel, panel_layout = _titled_panel("SEA STATE")
        self._state = QLabel("Waiting for wave record")
        self._state.setObjectName("panelSubtitle")
        self._state.setWordWrap(True)
        self._state.setAlignment(Qt.AlignCenter)
        panel_layout.addWidget(self._state)
        self._metric_grid = QGridLayout()
        self._metric_grid.setHorizontalSpacing(10)
        self._metric_grid.setVerticalSpacing(8)
        self._cards = {"Hs": WaveMetricCard("Significant Wave Height (Hs)", "source value"),
                       "Hmax": WaveMetricCard("Maximum Wave Height (Hmax)", "source value")}
        panel_layout.addLayout(self._metric_grid)
        layout.addWidget(panel)

        self._plot_grid = QGridLayout()
        self._plot_grid.setHorizontalSpacing(12)
        self._plot_grid.setVerticalSpacing(10)
        wave_panel, wave_layout = _titled_panel("WAVE HEIGHT AND DIRECTION (FROM)")
        self._wave_rose = DirectionalRoseWidget()
        wave_layout.addWidget(self._wave_rose, 1)
        current_panel, current_layout = _titled_panel("CURRENT SPEED AND DIRECTION (TOWARDS)")
        self._current_rose = DirectionalRoseWidget()
        self._current_rose.mode = "current"
        self._current_legend = QLabel("Current vector unavailable")
        self._current_legend.setObjectName("panelSubtitle")
        self._current_legend.setWordWrap(True)
        self._current_legend.setAlignment(Qt.AlignCenter)
        current_layout.addWidget(self._current_rose, 1)
        current_layout.addWidget(self._current_legend)
        self._plot_panels = (wave_panel, current_panel)
        layout.addLayout(self._plot_grid, 1)

        self._detail_cards = {d["label"]: WaveMetricCard(d["label"], "source value", compact=True)
                              for d in WAVE_PARAMETER_DEFINITIONS if d["aliases"] not in (HS_ALIASES, HMAX_ALIASES)}
        self._detail_grid = QGridLayout()
        self._detail_grid.setHorizontalSpacing(8)
        self._detail_grid.setVerticalSpacing(6)
        if self._detail_cards:
            detail_panel, detail_layout = _titled_panel("WAVE PARAMETERS")
            detail_layout.addLayout(self._detail_grid)
            layout.addWidget(detail_panel)

        trend_panel, trend_layout = _titled_panel("WAVE TRENDS")
        self._trend = WaveTrendWidget()
        trend_layout.addWidget(self._trend)
        layout.addWidget(trend_panel)
        self._resize_layouts(self.width())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._resize_layouts(event.size().width())

    def _resize_layouts(self, width: int) -> None:
        _place_grid(self._metric_grid, list(self._cards.values()), 2 if width >= 520 else 1)
        detail = 4 if width >= 1100 else 3 if width >= 780 else 2 if width >= 480 else 1
        _place_grid(self._detail_grid, list(self._detail_cards.values()), detail)
        _place_grid(self._plot_grid, self._plot_panels, 2 if width >= 860 else 1)

    def _set_metric(self, key: str, record, aliases) -> None:
        value, name = _first_value(record, aliases)
        if value is None:
            self._cards[key].set_value(None, None)
        else:
            self._cards[key].set_value(value, display_unit(record, name) or "unit not established")

    def update_snapshot(self, snapshot) -> None:
        state = snapshot.wave_tide
        record = state.latest_wave
        if record is None:
            self._state.setText("Waiting for wave record")
            return
        received = record.received_at.astimezone(timezone.utc)
        self._state.setText(f"{record.source_format} · latest wave record at {received:%H:%M:%S} UTC · "
                            f"source {state.status}")
        self._set_metric("Hs", record, HS_ALIASES)
        self._set_metric("Hmax", record, HMAX_ALIASES)
        self._wave_rose.set_wave_records(state.wave_history)
        # MIDAS DWR carries D/U/V on T (tide) lines; 730D on W records.
        current_records = state.tide_history if record.source_format == "MidasDWR" else state.wave_history
        self._current_rose.set_current_records(current_records)
        current = current_records[-1] if current_records else None
        vector = derive_current_vector(current) if current is not None else None
        if vector is None:
            self._current_legend.setText("Current vector unavailable for this source record")
        else:
            heading = current.value("Dir")
            if heading is None:
                heading = current.value("D")
            self._current_legend.setText(
                f"Current Speed: {vector['speed']:.3f} kts   Current Direction: {vector['direction']:.1f}°\n"
                f"Sensor Heading: {heading:.1f}°   Mean X Velocity: {current.value('U'):.3f} m/s   "
                f"Mean Y Velocity: {current.value('V'):.3f} m/s")
        self._trend.set_records(state.wave_history)
        for definition in WAVE_PARAMETER_DEFINITIONS:
            card = self._detail_cards.get(definition["label"])
            if card is None:
                continue
            field = _find_record_field(record, definition["aliases"])
            if field is None:
                card.set_value(None, None)
            else:
                card.set_value(field.value, display_unit(record, field.name) or "unit not established")


class TidePage(QWidget):
    def __init__(self, sensor_depth: Optional[float]):
        super().__init__()
        self.sensor_depth = sensor_depth
        layout = _scroll_page(self, 10)
        self._status = QLabel("Waiting for tide record")
        self._status.setObjectName("panelSubtitle")
        self._status.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._status)
        self._panels = QGridLayout()
        self._panels.setHorizontalSpacing(12)
        self._panels.setVerticalSpacing(12)

        self.table_panel, table_layout = _titled_panel("TIDE DATA")
        self._title = self.table_panel.findChild(QLabel, "panelTitle")
        rows = len(TIDE_PARAMETER_DEFINITIONS)
        self._table = QTableWidget(rows, 3)
        self._table.setHorizontalHeaderLabels(["Parameter", "Value", "Unit"])
        self._table.verticalHeader().setVisible(False)
        self._table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self._table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._table.setMinimumHeight(44 + 31 * rows)
        for row, definition in enumerate(TIDE_PARAMETER_DEFINITIONS):
            self._table.setItem(row, 0, QTableWidgetItem(definition["label"]))
        table_layout.addWidget(self._table)

        self.gauge_panel, gauge_layout = _titled_panel("WATER LEVEL · TEMPERATURE · CONDUCTIVITY")
        gauges = QHBoxLayout()
        gauges.setSpacing(12)
        self.water_level = WaterLevelGaugeWidget(sensor_depth)
        self.temperature = ScaledThermometerWidget("TEMPERATURE (°C)", 0, 40, 5)
        self.conductivity = NeedleGaugeWidget("CONDUCTIVITY (mS/cm)", "mS/cm", 0, 60, 10, 2)
        gauges.addWidget(self.water_level, 3)
        gauges.addWidget(self.temperature, 2)
        gauges.addWidget(self.conductivity, 4)
        gauge_layout.addLayout(gauges)
        layout.addLayout(self._panels)
        layout.addStretch()
        self._resize_grid(self.width())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._resize_grid(event.size().width())

    def _resize_grid(self, width: int) -> None:
        while self._panels.count():
            self._panels.takeAt(0)
        if width >= 1250:
            self._panels.addWidget(self.table_panel, 0, 0)
            self._panels.addWidget(self.gauge_panel, 0, 1)
            self._panels.setColumnStretch(0, 2)
            self._panels.setColumnStretch(1, 5)
        else:
            self._panels.addWidget(self.gauge_panel, 0, 0)
            self._panels.addWidget(self.table_panel, 1, 0)
            self._panels.setColumnStretch(0, 1)
            self._panels.setColumnStretch(1, 0)

    def update_snapshot(self, snapshot) -> None:
        state = snapshot.wave_tide
        record = state.latest_tide
        if record is None:
            self._status.setText("Waiting for tide record")
            return
        self._status.setText(f"{record.source_format} · tide source {state.status}")
        received = record.received_at.astimezone(timezone.utc)
        self._title.setText(f"TIDE DATA AT {received:%H:%M:%S %d-%b-%Y} UTC")
        for row, definition in enumerate(TIDE_PARAMETER_DEFINITIONS):
            value, name = _first_value(record, definition["aliases"])
            item = QTableWidgetItem("" if value is None else f"{value:.3f}")
            item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self._table.setItem(row, 1, item)
            self._table.setItem(row, 2, QTableWidgetItem("" if value is None else display_unit(record, name) or ""))
        fresh = state.status == "connected"
        for gauge, aliases in ((self.water_level, ("Depth", "p")), (self.temperature, ("Temperature", "T")),
                               (self.conductivity, ("Conductivity", "C"))):
            value, name = _first_value(record, aliases)
            gauge.set_value(value, display_unit(record, name) if name else None, fresh)


class CurrentPage(QWidget):
    """ADCP / Current profile in the legacy Current Data layout"""

    def __init__(self):
        super().__init__()
        layout = _scroll_page(self, 9)
        self._status = QLabel("Waiting for Current source")
        self._status.setObjectName("panelSubtitle")
        self._status.setAlignment(Qt.AlignCenter)
        self._status.setWordWrap(True)
        layout.addWidget(self._status)
        self._error = QLabel()
        self._error.setObjectName("waveUnavailable")
        self._error.setAlignment(Qt.AlignCenter)
        self._error.setWordWrap(True)
        self._error.hide()
        layout.addWidget(self._error)
        self._grid = QGridLayout()
        self._grid.setHorizontalSpacing(12)
        self._grid.setVerticalSpacing(10)

        trend_panel, trend_layout = _titled_panel("SPEED AND DIRECTION HISTORY")
        self._trends = [CurrentTrendWidget(level) for level in LEVELS]
        rose_panel, rose_layout = _titled_panel("CURRENT (TOWARDS)")
        self._roses = [CurrentRoseWidget(level) for level in LEVELS]
        for trend, rose in zip(self._trends, self._roses):
            trend_layout.addWidget(trend, 1)
            rose_layout.addWidget(rose, 1)

        table_panel, table_layout = _titled_panel("CURRENT PROFILE")
        self._table = QTableWidget(0, 3)
        self._table.setHorizontalHeaderLabels(["Water Depth", "Current Speed", "Current Dir (to)"])
        self._table.verticalHeader().setVisible(False)
        self._table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._table.setSelectionMode(QAbstractItemView.NoSelection)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._table.setMinimumHeight(320)
        table_layout.addWidget(self._table)
        self._footer = QLabel("Current Profile: no record")
        self._footer.setAlignment(Qt.AlignCenter)
        table_layout.addWidget(self._footer)

        profile_panel, profile_layout = _titled_panel("DEPTH PROFILE")
        self._profile = CurrentProfileWidget()
        profile_layout.addWidget(self._profile)

        self._panels = [trend_panel, rose_panel, table_panel, profile_panel]
        layout.addLayout(self._grid, 1)
        self._resize_layouts(self.width())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._resize_layouts(event.size().width())

    def _resize_layouts(self, width: int) -> None:
        _place_grid(self._grid, self._panels, 4 if width >= 1200 else 2 if width >= 700 else 1)

    def _set_error(self, message) -> None:
        self._error.setText(f"Last frame problem: {message}")
        self._error.setVisible(bool(message))

    def _clear(self) -> None:
        for trend, rose in zip(self._trends, self._roses):
            trend.set_data([], None)
            rose.set_vector(None, None)
        self._profile.set_profile([], 10.0)
        self._table.setRowCount(0)
        self._footer.setText("Current Profile: no record")

    def update_snapshot(self, snapshot) -> None:
        state = snapshot.current
        if state is None or state.latest is None:
            self._status.setText(f"Current source: {state.status if state else 'not_started'}")
            self._set_error(state.error if state else None)
            self._clear()
            return
        record, display, received_at = state.latest.record, state.latest.display, state.latest.received_at
        received = received_at.astimezone(timezone.utc)
        status = f"{record.data_format.value} · source {state.status} · received {received:%H:%M:%S} UTC"
        if record.temperature is not None:
            status += f" · Water Temperature {record.temperature:.2f} °C"
        self._status.setText(status)
        self._set_error(state.error)

        speeds = [b.speed_kts for b in record.bins] + [row[c] for row in state.history for c in (1, 3, 5)]
        speed_max = speed_axis_max(speeds)
        for level, trend, rose in zip(LEVELS, self._trends, self._roses):
            depth = display.rose_depth.get(level)
            trend.set_data(history_series(state.history, level), depth, speed_max)
            vector = display.rose.get(level)
            rose.set_vector(None if vector is None else (vector.speed, vector.direction), depth, speed_max)
        self._profile.set_profile([(b.depth, b.speed_kts, b.dir_deg) for b in record.bins],
                                  depth_axis_max([b.depth for b in record.bins]), speed_max)

        self._table.setRowCount(len(display.grid))
        last = len(display.grid) - 1
        colors = {0: LEVEL_COLORS["surface"], last // 2: LEVEL_COLORS["middle"], last: LEVEL_COLORS["deepest"]}
        for row, cells in enumerate(display.grid):
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignCenter)
                if row in colors:
                    item.setForeground(QColor(colors[row]))
                self._table.setItem(row, column, item)
        when = record.record_time or received
        self._footer.setText(f"Current Profile at {when:%H:%M:%S %d-%b-%Y}{'' if record.record_time else ' UTC'}")


PITCH_COLOR, ROLL_COLOR, HEAVE_COLOR = "#E21836", "#3B3D40", "#1F4FD8"
LED_OFF, LED_YES, LED_NO = "#BFC2C6", "#76B82A", "#E21836"


class MotionTrendWidget(QWidget):
    """Shared-Y line chart over the last 60 s of per-second motion history."""

    def __init__(self, unit: str, series, axis_label: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMinimumHeight(150)
        self.unit, self.series, self.axis_label = unit, list(series), axis_label
        self.points: dict = {key: [] for key, _, _ in self.series}

    def set_history(self, history) -> None:
        self.points = {key: [(datetime.fromisoformat(p["time"]).timestamp(), p[key])
                             for p in history if p.get(key) is not None]
                       for key, _, _ in self.series}
        self.update()

    def series_points(self, key: str) -> list:
        """Points split into runs; a gap over 1 s starts a new run (gaps stay gaps)."""
        runs: list = []
        for point in self.points[key]:
            if runs and point[0] - runs[-1][-1][0] <= 1:
                runs[-1].append(point)
            else:
                runs.append([point])
        return runs

    def paintEvent(self, event) -> None:
        painter = _begin(self)
        w, h = self.width(), self.height()
        plot = QRectF(52, 28, w - 52 - 12, h - 28 - 26)
        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QColor(NAVY))
        painter.drawText(QRectF(4, 4, 80, 18), Qt.AlignLeft | Qt.AlignVCenter, f"({self.unit})")
        x = w - 12
        for _, label, color in reversed(self.series):
            width = painter.fontMetrics().horizontalAdvance(label)
            x -= width
            painter.setPen(QColor(NAVY))
            painter.drawText(QRectF(x, 4, width, 18), Qt.AlignLeft | Qt.AlignVCenter, label)
            painter.setPen(QPen(QColor(color), 2.5))
            painter.drawLine(QPointF(x - 22, 13), QPointF(x - 6, 13))
            x -= 34
        painter.setPen(QPen(QColor("#DBDCDD"), 1))
        painter.setBrush(QColor("#F7F8FA"))
        painter.drawRoundedRect(plot, 4, 4)
        painter.setPen(QColor(MUTED))
        painter.drawText(QRectF(plot.left(), plot.bottom() + 4, plot.width(), 18), Qt.AlignCenter, self.axis_label)
        everything = [p for points in self.points.values() for p in points]
        if not everything:
            painter.drawText(plot, Qt.AlignCenter, "N/A")
            painter.end()
            return
        low, high = min(v for _, v in everything), max(v for _, v in everything)
        pad = (high - low) * 0.1 if high > low else 0.5
        low, high = low - pad, high + pad
        t0 = min(t for t, _ in everything)
        t1 = max(max(t for t, _ in everything), t0 + 60)
        for index in range(5):
            level = low + index / 4 * (high - low)
            y = plot.bottom() - index / 4 * plot.height()
            painter.setPen(QPen(QColor("#E3E5E8"), 1))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(QColor(NAVY))
            painter.drawText(QRectF(0, y - 8, plot.left() - 6, 16), Qt.AlignRight | Qt.AlignVCenter, f"{level:.2f}")

        def screen(point) -> QPointF:
            return QPointF(plot.left() + (point[0] - t0) / (t1 - t0) * plot.width(),
                           plot.bottom() - (point[1] - low) / (high - low) * plot.height())

        painter.setClipRect(plot)
        for key, _, color in self.series:
            painter.setPen(QPen(QColor(color), 1.8))
            for run in self.series_points(key):
                if len(run) == 1:
                    painter.drawPoint(screen(run[0]))
                else:
                    painter.drawPolyline(QPolygonF([screen(p) for p in run]))
        painter.end()


def _card(title: str, *content) -> QFrame:
    card = QFrame()
    card.setObjectName("motionCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(12, 8, 12, 10)
    caption = QLabel(title)
    caption.setObjectName("motionCaption")
    layout.addWidget(caption)
    for item in content:
        if isinstance(item, QWidget):
            layout.addWidget(item, 1)
        else:
            layout.addLayout(item, 1)
    return card


def _stats_table() -> QTableWidget:
    table = QTableWidget(3, 3)
    table.setHorizontalHeaderLabels(["AVG", "MIN", "MAX"])
    table.setVerticalHeaderLabels(["Heave (m)", "Pitch (°)", "Roll (°)"])
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    table.verticalHeader().setSectionResizeMode(QHeaderView.Stretch)
    table.setMinimumHeight(110)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    return table


def _num(value, decimals: int, suffix: str = "") -> str:
    return "N/A" if value is None else f"{value:.{decimals}f}{suffix}"


def _set_cell(table: QTableWidget, row: int, column: int, text: str) -> None:
    item = QTableWidgetItem(text)
    item.setTextAlignment(Qt.AlignCenter)
    table.setItem(row, column, item)


class MotionPage(QWidget):
    """TSS1 motion: pitch/roll/heave trends, clinometers, heave tank, statistics and CAP437 (SPEC 6.A §10)."""

    STYLE = """
#motionCard { background: #FFFFFF; border: 1px solid #DBDCDD; border-radius: 10px; }
#motionCaption { font-size: 11px; font-weight: 600; color: #6B6D6F; }
#motionReadoutName { font-size: 16px; font-weight: 600; color: #0B2D71; }
#motionReadout { font-size: 30px; font-weight: 700; color: #0B2D71; }
#motionMeta { color: #6B6D6F; }
#motionError { color: #B3261E; font-weight: 600; }
QTableWidget { background: #FFFFFF; gridline-color: #E3E5E8; border: none; }
QHeaderView::section { background: #F3F4F6; color: #0B2D71; font-weight: 600; border: none; padding: 4px; }
"""

    def __init__(self, freshness_seconds: float = 60.0):
        super().__init__()
        self._freshness_seconds = freshness_seconds
        self.setStyleSheet(self.STYLE)
        self.values: dict = {}
        root = QVBoxLayout(self)
        root.setSpacing(10)

        header = QHBoxLayout()
        self._status = QLabel("Motion source: not_started")
        self._status.setObjectName("panelTitle")
        header.addWidget(self._status)
        header.addStretch()
        for key, caption in (("age", "Data age:"), ("updated", "Last update:")):
            meta = QLabel(caption)
            meta.setObjectName("motionMeta")
            self.values[key] = QLabel("N/A")
            header.addWidget(meta)
            header.addWidget(self.values[key])
        root.addLayout(header)
        self._error = QLabel()
        self._error.setObjectName("motionError")
        self._error.hide()
        root.addWidget(self._error)

        self.leds = {"settled": IndicatorLight("Sensor Settled: N/A"), "logging": IndicatorLight("Logging Enabled: N/A")}
        for led in self.leds.values():
            led.setMinimumWidth(200)
        self.trends = [
            MotionTrendWidget("°", [("pitch", "Pitch", PITCH_COLOR), ("roll", "Roll", ROLL_COLOR)],
                              "Previous Sixty Seconds"),
            MotionTrendWidget("m", [("heave", "Heave", HEAVE_COLOR)], "Previous Sixty Seconds")]
        self.window_table, self.minute_table = _stats_table(), _stats_table()
        self.clinometers = {"pitch": ClinometerWidget("Pitch Clinometer", color=PITCH_COLOR),
                            "roll": ClinometerWidget("Roll Clinometer", color=ROLL_COLOR)}
        self.heave_tank = HeaveTankWidget("Heave")

        left = QVBoxLayout()
        left.addWidget(_card("PITCH AND ROLL", self.trends[0]), 3)
        heave_card = _card("HEAVE", self.trends[1])
        heave_card.layout().insertWidget(1, self.leds["settled"])
        left.addWidget(heave_card, 3)
        tables = QHBoxLayout()
        tables.addWidget(_card("CURRENT WINDOW", self.window_table))
        tables.addWidget(_card("LAST MINUTE SUMMARY", self.minute_table))
        left.addLayout(tables, 2)

        incline = QGridLayout()
        for column, key in enumerate(("pitch", "roll")):
            name = QLabel(key.title())
            name.setObjectName("motionReadoutName")
            self.values[key] = QLabel("N/A")
            self.values[key].setObjectName("motionReadout")
            for row, widget in enumerate((name, self.values[key])):
                widget.setAlignment(Qt.AlignCenter)
                incline.addWidget(widget, row, column)
            incline.addWidget(self.clinometers[key], 2, column)
        heave = QHBoxLayout()
        heave.addWidget(self.heave_tank, 1)
        readout = QVBoxLayout()
        readout.addStretch()
        name = QLabel("Heave (at sensor)")
        name.setObjectName("motionReadoutName")
        self.values["heave"] = QLabel("N/A")
        self.values["heave"].setObjectName("motionReadout")
        for widget in (name, self.values["heave"], self.leds["logging"]):
            readout.addWidget(widget)
        readout.addStretch()
        heave.addLayout(readout, 1)
        self.cap437_title = self.values["cap437"] = QLabel("CAP 437: N/A")
        self.cap437_title.setObjectName("motionReadoutName")
        self.cap437_table = QTableWidget(1, 5)
        self.cap437_table.setHorizontalHeaderLabels(["ROLL PORT", "ROLL STBD", "PITCH UP", "PITCH DOWN", "HEAVE"])
        self.cap437_table.verticalHeader().setVisible(False)
        self.cap437_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.cap437_table.setFixedHeight(70)
        right = QVBoxLayout()
        right.addWidget(_card("INCLINATION", incline), 4)
        right.addWidget(_card("HEAVE AT SENSOR", heave), 3)
        right.addWidget(_card("CAP437", self.cap437_title, self.cap437_table), 1)

        body = QHBoxLayout()
        body.setSpacing(10)
        body.addLayout(left, 5)
        body.addLayout(right, 4)
        root.addLayout(body, 1)
        self._show(None)

    def update_snapshot(self, snapshot) -> None:
        self._show(motion_view(snapshot.motion, self._freshness_seconds))

    def _show(self, view) -> None:
        view = view or {}
        latest = view.get("latest")
        stale = bool(view and view["stale"])
        fmt = f"{view['source_format']} " if view.get("source_format") else ""
        status = view.get("status") or "not_started"
        self._status.setText(f"{fmt}Motion source: {status}{' (STALE)' if stale and latest else ''}")
        self._error.setText(view.get("error") or "")
        self._error.setVisible(bool(view.get("error")))
        latest = latest or {}
        for key, unit in (("pitch", "°"), ("roll", "°"), ("heave", "m")):
            self.values[key].setText(_num(latest.get(key), 2, f" {unit}"))
        for key, clinometer in self.clinometers.items():
            clinometer.set_value(latest.get(key), stale)
        self.heave_tank.set_value(latest.get("heave"), stale)
        settled = latest.get("sensor_settled")
        self.leds["settled"].set_state(*self._led("Sensor Settled", settled if latest else None))
        self.leds["logging"].set_state(*self._led("Logging Enabled", view.get("logging_enabled")))

        cap = view.get("cap437") or {}
        self.cap437_title.setText(cap.get("text") or "CAP 437: N/A")
        for column, key in enumerate(("roll_min", "roll_max", "pitch_max", "pitch_min")):
            _set_cell(self.cap437_table, 0, column, _num(cap.get(key), 1, "°"))
        _set_cell(self.cap437_table, 0, 4, _num(cap.get("max_heave"), 2, " m"))

        age = view.get("age_seconds")
        self.values["age"].setText("N/A" if age is None else f"{int(age)} s")
        self.values["updated"].setText(view.get("last_update_time") or "N/A")
        for trend in self.trends:
            trend.set_history(view.get("history", []))
        statistics = view.get("statistics") or {}
        self._fill(self.window_table, statistics.get("window"))
        self._fill(self.minute_table, statistics.get("last_minute"))

    @staticmethod
    def _led(name: str, state) -> tuple:
        if state is None:
            return LED_OFF, f"{name}: N/A"
        return (LED_YES, f"{name}: Yes") if state else (LED_NO, f"{name}: No")

    @staticmethod
    def _fill(table: QTableWidget, summary) -> None:
        summary = summary or {}
        for row, (field, decimals) in enumerate((("heave", 2), ("pitch", 1), ("roll", 1))):
            for column, stat in enumerate(("avg", "min", "max")):
                _set_cell(table, row, column, _num(summary.get(f"{field}_{stat}"), decimals))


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


def overview_url(address: str, tab: str = "overview") -> str:
    return f"{address}/#embed" if tab == "overview" else f"{address}/#embed-{tab}"


def _web_view(url: str) -> QWidget:
    from PySide6.QtWebEngineWidgets import QWebEngineView  # lazy: needs AA_ShareOpenGLContexts (set in main)

    view = QWebEngineView()
    view.setUrl(QUrl(url))
    return view


class WebTabPage(QWidget):
    """A Modern web tab (web_modern embed mode: Overview or Weather) inside the desktop window; zoomed to fit 1080p."""
    DESIGN_SIZE = (1920, 1080)

    def __init__(self, url: str, view_factory=_web_view):
        super().__init__()
        self.url = url
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.view = view_factory(url)
        layout.addWidget(self.view)

    @classmethod
    def zoom_for(cls, width: int, height: int) -> float:
        return max(0.5, min(1.0, width / cls.DESIGN_SIZE[0], height / cls.DESIGN_SIZE[1]))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self.view, "setZoomFactor"):
            self.view.setZoomFactor(self.zoom_for(self.width(), self.height()))

    def update_snapshot(self, snapshot) -> None:
        pass  # the page polls /api/modern itself


OverviewPage = WebTabPage  # T34 name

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
    def __init__(self, settings, runtime, web_dashboard, overview_view_factory=_web_view):
        super().__init__()
        self.settings = settings
        self.runtime = runtime
        self.web_dashboard = web_dashboard
        self.setWindowTitle("MetRTGen2 Meteorological Data")
        self.resize(1500, 950)
        self.setStyleSheet(STYLESHEET)

        central = QWidget()
        layout = QVBoxLayout(central)
        self.title = QLabel("MetOcean Live Data")
        self.title.setObjectName("operatorTitle")
        self.title.setAlignment(Qt.AlignCenter)
        self.status_bar = StatusBar(settings.sensor.freshness_threshold_seconds)
        self.sensor_tabs = SensorTabs(settings)
        self.overview = WebTabPage(overview_url(web_dashboard.address), overview_view_factory)
        self.sensor_tabs.tabs.insertTab(0, self.overview, "Overview")
        meteorology = next((p for p in self.sensor_tabs.pages if isinstance(p, MeteorologyPage)), None)
        if meteorology is not None:  # the web Weather page replaces the Qt Meteorology page (owner, 2026-12-09)
            index = self.sensor_tabs.tabs.indexOf(meteorology)
            self.sensor_tabs.tabs.removeTab(index)
            self.sensor_tabs.pages.remove(meteorology)
            meteorology.deleteLater()
            self.weather = WebTabPage(overview_url(web_dashboard.address, "weather"), overview_view_factory)
            self.sensor_tabs.tabs.insertTab(index, self.weather, "Weather")
        old_pages = [p for p in self.sensor_tabs.pages if isinstance(p, (WavePage, TidePage))]
        if old_pages:  # one web Waves & Tide page replaces the Qt Wave and Tide pages
            index = min(self.sensor_tabs.tabs.indexOf(p) for p in old_pages)
            for page in old_pages:
                self.sensor_tabs.tabs.removeTab(self.sensor_tabs.tabs.indexOf(page))
                self.sensor_tabs.pages.remove(page)
                page.deleteLater()
            self.waves = WebTabPage(overview_url(web_dashboard.address, "waves"), overview_view_factory)
            self.sensor_tabs.tabs.insertTab(index, self.waves, "Waves & Tide")
        current = next((p for p in self.sensor_tabs.pages if isinstance(p, CurrentPage)), None)
        if current is not None:  # the web Current page replaces the Qt Current page
            index = self.sensor_tabs.tabs.indexOf(current)
            self.sensor_tabs.tabs.removeTab(index)
            self.sensor_tabs.pages.remove(current)
            current.deleteLater()
            self.current = WebTabPage(overview_url(web_dashboard.address, "current"), overview_view_factory)
            self.sensor_tabs.tabs.insertTab(index, self.current, "Current")
        motion = next((p for p in self.sensor_tabs.pages if isinstance(p, MotionPage)), None)
        if motion is not None:  # the web Motion page replaces the Qt Motion page
            index = self.sensor_tabs.tabs.indexOf(motion)
            self.sensor_tabs.tabs.removeTab(index)
            self.sensor_tabs.pages.remove(motion)
            motion.deleteLater()
            self.motion = WebTabPage(overview_url(web_dashboard.address, "motion"), overview_view_factory)
            self.sensor_tabs.tabs.insertTab(index, self.motion, "Motion")
        self.sensor_tabs.tabs.setCurrentIndex(0)
        layout.addWidget(self.title)
        layout.addWidget(self.status_bar)
        open_web = QPushButton("Open web dashboard")
        open_web.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.web_dashboard.address)))
        layout.addWidget(open_web, 0, Qt.AlignRight)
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
    if settings.demo.seed_history_hours > 0:
        seed_demo_history(runtime.model, settings.demo.seed_history_hours, settings.tide_wave.head_depth or 0.0)
    runtime.start()
    web_bind_address = os.environ.get("METRTGEN2_WEB_BIND_ADDRESS", "0.0.0.0")
    web_port = int(os.environ.get("METRTGEN2_WEB_PORT", settings.dashboard.port))
    by_section = {s.section.casefold(): s.freshness_threshold_seconds for s in settings.sensors}
    freshness = {key: by_section[section] for key, section in
                 (("met", "met_source"), ("wave_tide", "tidewave_source"), ("current", "current_source"),
                  ("motion", "motion_source")) if section in by_section}
    web_dashboard = LocalWebDashboard(runtime.model, web_bind_address, web_port, settings.tide_wave.head_depth,
                                      freshness.get("motion", 60.0),
                                      settings.amol.location_name if settings.amol else "", freshness,
                                      settings.operational_limits,
                                      current_slice_seconds=settings.operational_display.current_slice_seconds)
    web_dashboard.start()
    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)  # required by the embedded Overview web view
    app = QApplication(sys.argv)
    window = OperatorMainWindow(settings, runtime, web_dashboard)
    window.show()
    raise SystemExit(app.exec())


launch_operator_dashboard = main
