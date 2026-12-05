"""Desktop Current (ADCP) widgets: trends, roses, depth profile (SPEC 6.A §9)."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QWidget

LEVELS = ("surface", "middle", "deepest")  # top -> bottom on screen
LEVEL_COLORS = {"surface": "#E020E0", "middle": "#F28C00", "deepest": "#8A8AC8"}
SPEED_COLOR = "#1F4FD8"
DIRECTION_COLOR = "#E21836"
GRID_COLOR = "#2E8B2E"
PLOT_BACKGROUND = "#D0D0D0"
DEFAULT_SPEED_MAX = 2.0
HISTORY_COLUMNS = {"deepest": (1, 2), "middle": (3, 4), "surface": (5, 6)}
NAVY, MUTED = "#0B2D71", "#6B6D6F"
ROSE_FILL, ROSE_RING = "#2F8CFF", "#1038A0"
COMPASS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def speed_axis_max(values, floor: float = DEFAULT_SPEED_MAX) -> float:
    """Whole-knot axis: floor unless the peak exceeds it."""
    peak = max((v for v in values if v is not None), default=0.0)
    return float(math.ceil(peak)) if peak > floor else floor


def depth_axis_max(depths) -> float:
    return max(10, math.ceil(max(depths, default=0) / 10) * 10)


def history_series(history, level: str) -> list:
    speed_col, dir_col = HISTORY_COLUMNS[level]
    return [(row[0], row[speed_col], row[dir_col]) for row in history]


def depth_caption(depth: Optional[float]) -> str:
    return "-- below CD" if depth is None else f"{depth:.0f}m below CD"


def _font() -> QFont:
    return QFont("Segoe UI", 8)


def _begin(widget: QWidget) -> QPainter:
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.fillRect(widget.rect(), QColor("#FFFFFF"))
    painter.setFont(_font())
    return painter


def _expanding(widget: QWidget, width: int, height: int) -> None:
    widget.setMinimumSize(width, height)
    widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class CurrentTrendWidget(QWidget):
    def __init__(self, level: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        _expanding(self, 280, 140)
        self.level = level
        self.samples: list = []
        self.depth: Optional[float] = None
        self.speed_max = DEFAULT_SPEED_MAX

    def set_data(self, samples, depth: Optional[float], speed_max: float = DEFAULT_SPEED_MAX) -> None:
        self.samples, self.depth, self.speed_max = list(samples), depth, speed_max
        self.update()

    def paintEvent(self, event) -> None:
        painter = _begin(self)
        w, h = self.width(), self.height()
        plot = QRectF(46, 8, w - 46 - 46, h - 8 - 38)
        painter.fillRect(plot, QColor(PLOT_BACKGROUND))
        for i in range(5):
            f = i / 4
            y = plot.bottom() - f * plot.height()
            painter.setPen(QPen(QColor(GRID_COLOR), 1))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(QColor(SPEED_COLOR))
            painter.drawText(QRectF(0, y - 8, plot.left() - 4, 16), Qt.AlignRight | Qt.AlignVCenter,
                             f"{self.speed_max * f:.1f}")
            painter.setPen(QColor(DIRECTION_COLOR))
            painter.drawText(QRectF(plot.right() + 4, y - 8, 42, 16), Qt.AlignLeft | Qt.AlignVCenter,
                             f"{360 * f:.0f}")
        caption = depth_caption(self.depth)
        painter.setPen(QColor(LEVEL_COLORS[self.level]))
        caption_rect = QRectF(plot.left(), h - 18, plot.width(), 16)
        painter.drawText(caption_rect, Qt.AlignLeft | Qt.AlignVCenter, caption)
        painter.drawText(caption_rect, Qt.AlignRight | Qt.AlignVCenter, caption)
        if not self.samples:
            painter.setPen(QColor(MUTED))
            painter.drawText(plot, Qt.AlignCenter, "Waiting for samples")
            painter.end()
            return
        start = self.samples[0][0]
        end = max(self.samples[-1][0], start + 60)
        painter.setPen(QColor(NAVY))
        for i in range(5):
            x = plot.left() + i / 4 * plot.width()
            stamp = datetime.fromtimestamp(start + i / 4 * (end - start), timezone.utc)
            painter.drawText(QRectF(x - 30, plot.bottom() + 2, 60, 16), Qt.AlignCenter, stamp.strftime("%H:%M:%S"))
        painter.setClipRect(plot)

        def x_of(ts):
            return plot.left() + (ts - start) / (end - start) * plot.width()

        speeds = [QPointF(x_of(ts), plot.bottom() - _clamp(s, 0, self.speed_max) / self.speed_max * plot.height())
                  for ts, s, _ in self.samples if s is not None]
        painter.setPen(QPen(QColor(SPEED_COLOR), 1.5))
        painter.drawPolyline(QPolygonF(speeds))
        painter.setPen(QPen(QColor(DIRECTION_COLOR), 1))
        painter.setBrush(QColor("#FFFFFF"))
        for ts, _, d in self.samples:
            if d is not None:
                y = plot.bottom() - _clamp(d, 0, 360) / 360 * plot.height()
                painter.drawRect(QRectF(x_of(ts) - 2.5, y - 2.5, 5, 5))
        painter.end()


class CurrentRoseWidget(QWidget):
    def __init__(self, level: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        _expanding(self, 150, 140)
        self.level = level
        self.vector = None  # (speed_kts, dir_deg_towards)
        self.depth: Optional[float] = None
        self.speed_max = DEFAULT_SPEED_MAX

    def set_vector(self, vector, depth: Optional[float], speed_max: float = DEFAULT_SPEED_MAX) -> None:
        self.vector, self.depth, self.speed_max = vector, depth, speed_max
        self.update()

    def paintEvent(self, event) -> None:
        painter = _begin(self)
        w, h = self.width(), self.height()
        radius = max(20, min(w - 56, h - 18 - 30) / 2)
        center = QPointF(w / 2, 22 + radius)
        painter.setPen(QPen(QColor(SPEED_COLOR), 1.5))
        painter.setBrush(QColor(ROSE_FILL))
        painter.drawEllipse(center, radius, radius)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(ROSE_RING), 2))
        painter.drawEllipse(center, radius / 2, radius / 2)
        for i, name in enumerate(COMPASS):
            angle = math.radians(i * 45 - 90)
            cos, sin = math.cos(angle), math.sin(angle)
            painter.setPen(QPen(QColor(ROSE_RING), 1))
            painter.drawLine(center, QPointF(center.x() + cos * radius, center.y() + sin * radius))
            painter.setPen(QColor(NAVY))
            label = QPointF(center.x() + cos * (radius + 13), center.y() + sin * (radius + 11))
            painter.drawText(QRectF(label.x() - 12, label.y() - 8, 24, 16), Qt.AlignCenter, name)
        painter.setPen(QColor(NAVY))
        painter.drawText(QPointF(center.x() + 4, center.y() - radius + 11), f"{self.speed_max:g}kts")
        painter.drawText(QPointF(center.x() + 4, center.y() - radius / 2 + 11), f"{self.speed_max / 2:g}kt")
        if self.vector is not None:
            speed, direction = self.vector
            length = radius * _clamp(speed, 0, self.speed_max) / self.speed_max
            angle = math.radians(direction - 90)
            painter.setPen(QPen(QColor(DIRECTION_COLOR), 2))
            painter.drawLine(center, QPointF(center.x() + math.cos(angle) * length,
                                             center.y() + math.sin(angle) * length))
        painter.setPen(QColor(LEVEL_COLORS[self.level]))
        painter.drawText(QRectF(0, h - 18, w, 18), Qt.AlignCenter, depth_caption(self.depth))
        painter.end()


class CurrentProfileWidget(QWidget):
    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        _expanding(self, 200, 320)
        self.rows: list = []  # [(depth, speed_kts, dir_deg)]
        self.depth_max = 10.0
        self.speed_max = DEFAULT_SPEED_MAX

    def set_profile(self, rows, depth_max: float = 10.0, speed_max: float = DEFAULT_SPEED_MAX) -> None:
        self.rows, self.depth_max, self.speed_max = list(rows), depth_max, speed_max
        self.update()

    def paintEvent(self, event) -> None:
        painter = _begin(self)
        w, h = self.width(), self.height()
        plot = QRectF(52, 34, w - 52 - 14, h - 34 - 34)
        painter.fillRect(plot, QColor(PLOT_BACKGROUND))
        step = 5 if self.depth_max <= 60 else 10
        depth = 0
        while depth <= self.depth_max:
            y = plot.top() + depth / self.depth_max * plot.height()
            painter.setPen(QPen(QColor(GRID_COLOR), 1))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(QColor(NAVY))
            painter.drawText(QRectF(18, y - 8, plot.left() - 22, 16), Qt.AlignRight | Qt.AlignVCenter, f"{depth:.0f}")
            depth += step
        for i in range(5):
            f = i / 4
            x = plot.left() + f * plot.width()
            painter.setPen(QPen(QColor(GRID_COLOR), 1))
            painter.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
            painter.setPen(QColor(SPEED_COLOR))
            painter.drawText(QRectF(x - 20, plot.top() - 16, 40, 14), Qt.AlignCenter, f"{self.speed_max * f:.1f}")
            painter.setPen(QColor(DIRECTION_COLOR))
            painter.drawText(QRectF(x - 20, plot.bottom() + 2, 40, 14), Qt.AlignCenter, f"{360 * f:.0f}")
        painter.setPen(QColor(SPEED_COLOR))
        painter.drawText(QRectF(plot.left(), 0, plot.width(), 16), Qt.AlignCenter, "Current Speed (kts)")
        painter.setPen(QColor(DIRECTION_COLOR))
        painter.drawText(QRectF(plot.left(), h - 16, plot.width(), 16), Qt.AlignCenter, "Current Direction To (°)")
        painter.save()
        painter.setPen(QColor(NAVY))
        painter.translate(2, plot.center().y())
        painter.rotate(-90)
        painter.drawText(QRectF(-plot.height() / 2, 0, plot.height(), 14), Qt.AlignCenter,
                         "Depth Below Chart Datum (m)")
        painter.restore()
        if self.rows:
            painter.setClipRect(plot)

            def y_of(d):
                return plot.top() + d / self.depth_max * plot.height()

            painter.setPen(QPen(QColor(SPEED_COLOR), 1.5))
            painter.drawPolyline(QPolygonF([QPointF(plot.left() + s / self.speed_max * plot.width(), y_of(d))
                                            for d, s, _ in self.rows]))
            painter.setPen(QPen(QColor(DIRECTION_COLOR), 1.5))
            painter.drawPolyline(QPolygonF([QPointF(plot.left() + r / 360 * plot.width(), y_of(d))
                                            for d, _, r in self.rows]))
        painter.end()
