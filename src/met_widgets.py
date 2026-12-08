"""QPainter gauges for the desktop Meteorology tab (SPEC 6.A §6 "MW widgets", §14 direction convention)."""
from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPolygonF, QRadialGradient)
from PySide6.QtWidgets import QWidget

BACKGROUND = FACE = "#FFFFFF"
BORDER = "#8C8F93"
TEXT = "#0B2D71"
MUTED = "#6B6D6F"
SPEED_BLUE = "#0066B2"
GUST_RED = "#E21836"
STALE = "#FAAB18"
WIND_GREEN = "#769231"
PRESSURE_ORANGE = "#E5601F"
TRACK = "#DBDCDD"


def _font(size: int, bold: bool = False) -> QFont:
    return QFont("Segoe UI", size, QFont.Bold if bold else QFont.Normal)


def _value_color(fresh: bool, color: str) -> str:
    return color if fresh else STALE


def _needle(painter: QPainter, center: QPointF, angle: float, length: float, width: float, color: str,
            tail: float = 0.0) -> None:
    """Filled triangle; angle in screen radians (0 = east, clockwise positive)."""
    direction = QPointF(math.cos(angle), math.sin(angle))
    normal = QPointF(-direction.y(), direction.x())
    tip = center + direction * length
    back = center - direction * tail
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(color))
    painter.drawPolygon(QPolygonF([tip, back + normal * width, back - normal * width]))


def _draw_face(painter: QPainter, center: QPointF, radius: float) -> None:
    gradient = QRadialGradient(center, radius)
    gradient.setColorAt(0.0, QColor(FACE))
    gradient.setColorAt(1.0, QColor(FACE))
    painter.setPen(QPen(QColor(BORDER), 2))
    painter.setBrush(QBrush(gradient))
    painter.drawEllipse(center, radius, radius)


def _point(center: QPointF, angle: float, distance: float) -> QPointF:
    return QPointF(center.x() + math.cos(angle) * distance, center.y() + math.sin(angle) * distance)


def _begin(widget: QWidget) -> QPainter:
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.fillRect(widget.rect(), QColor(BACKGROUND))
    return painter


def wind_pointer(center: QPointF, radius: float, degrees: float) -> dict:
    """FROM pointer geometry: arrowhead and ring marker at the FROM bearing, short tail opposite (Modern design)."""
    angle = math.radians(degrees - 90)
    normal = angle + math.pi / 2
    tip, neck = _point(center, angle, radius - 32), _point(center, angle, radius - 32 - 0.19 * radius)
    half, base = 0.08 * radius, _point(center, angle, radius + 9)
    return {
        "tail": _point(center, angle + math.pi, 0.16 * radius),
        "neck": neck,
        "head": [tip, _point(neck, normal, half), _point(neck, normal, -half)],
        "marker": [_point(center, angle, radius - 2), _point(base, normal, 7), _point(base, normal, -7)],
    }


class WindCompassWidget(QWidget):
    def __init__(self, reference: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMinimumSize(220, 240)
        self.reference = reference
        self.value: Optional[float] = None
        self.fresh = True

    def set_value(self, value: Optional[float], fresh: bool) -> None:
        self.value, self.fresh = value, fresh
        self.update()

    @property
    def text(self) -> str:
        return "--" if self.value is None else f"{self.value:.0f}°"

    @property
    def color(self) -> str:
        return _value_color(self.fresh, WIND_GREEN)

    @property
    def caption(self) -> str:
        return "Wind Direction (from)" + (f" · {self.reference.lower()}" if self.reference else "")

    def paintEvent(self, event) -> None:
        painter = _begin(self)
        w, h = self.width(), self.height()
        radius = min(w, h - 46) / 2 - 10
        center = QPointF(w / 2, 10 + radius)
        _draw_face(painter, center, radius)
        for degree in range(0, 360, 5):
            angle = math.radians(degree - 90)
            if degree % 45 == 0:
                length, pen = 12, QPen(QColor(TEXT), 2)
            else:
                length, pen = (7 if degree % 15 == 0 else 3), QPen(QColor(MUTED), 1)
            painter.setPen(pen)
            painter.drawLine(_point(center, angle, radius), _point(center, angle, radius - length))
        painter.setFont(_font(9, True))
        for index, name in enumerate(("N", "NE", "E", "SE", "S", "SW", "W", "NW")):
            p = _point(center, math.radians(index * 45 - 90), radius - 26)
            painter.setPen(QColor(GUST_RED if name == "N" else TEXT))
            painter.drawText(QRectF(p.x() - 14, p.y() - 9, 28, 18), Qt.AlignCenter, name)
        # Bow-up hull outline.
        length, width = 0.62 * radius, 0.17 * radius
        cx, top, bottom, half = center.x(), center.y() - length / 2, center.y() + length / 2, width / 2
        hull = QPainterPath(QPointF(cx, top))
        hull.cubicTo(cx + half, top + length * 0.2, cx + half, top + length * 0.55, cx + half * 0.8, bottom)
        hull.lineTo(cx - half * 0.8, bottom)
        hull.cubicTo(cx - half, top + length * 0.55, cx - half, top + length * 0.2, cx, top)
        painter.setPen(QPen(QColor(BORDER), 1))
        painter.setBrush(QColor(0, 102, 178, 26))
        painter.drawPath(hull)
        if self.value is not None:
            shape = wind_pointer(center, radius, self.value)
            painter.setPen(QPen(QColor(BORDER), 4))
            painter.drawLine(shape["tail"], center)
            painter.setPen(QPen(QColor(self.color), 4))
            painter.drawLine(center, shape["neck"])
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(self.color))
            painter.drawPolygon(QPolygonF(shape["head"]))
            painter.drawPolygon(QPolygonF(shape["marker"]))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(MUTED))
        painter.drawEllipse(center, 7, 7)
        painter.setPen(QColor(TEXT))
        painter.setFont(_font(17, True))
        painter.drawText(QRectF(0, h - 40, w, 24), Qt.AlignCenter, self.text)
        painter.setPen(QColor(MUTED))
        painter.setFont(_font(8))
        painter.drawText(QRectF(0, h - 16, w, 16), Qt.AlignCenter, self.caption)
        painter.end()


class WindSpeedDialWidget(QWidget):
    def __init__(self, maximum: float = 30.0, unit: str = "kts", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMinimumSize(220, 190)
        self.maximum, self.unit = maximum, unit
        self.speed: Optional[float] = None
        self.gust: Optional[float] = None
        self.fresh = True

    def set_values(self, speed: Optional[float], gust: Optional[float], fresh: bool) -> None:
        self.speed, self.gust, self.fresh = speed, gust, fresh
        self.update()

    @property
    def texts(self) -> tuple[str, str]:
        return ("--" if self.speed is None else f"Speed {self.speed:.1f} {self.unit}",
                "--" if self.gust is None else f"Gust {self.gust:.1f} {self.unit}")

    def _angle(self, value: float) -> float:
        return math.radians(150 + 240 * min(1.0, max(0.0, value / self.maximum)))

    def paintEvent(self, event) -> None:
        painter = _begin(self)
        w, h = self.width(), self.height()
        radius = min(w / 2 - 16, (h - 62) / 1.45)
        center = QPointF(w / 2, 14 + radius)
        band = QRectF(center.x() - radius, center.y() - radius, 2 * radius, 2 * radius)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(TRACK), 12, Qt.SolidLine, Qt.FlatCap))
        painter.drawArc(band, 210 * 16, -240 * 16)
        gradient = QConicalGradient(center, 210)
        for stop, color in ((0.0, WIND_GREEN), (0.333, GUST_RED), (0.45, GUST_RED), (0.555, PRESSURE_ORANGE),
                            (0.667, STALE), (0.8, WIND_GREEN), (1.0, WIND_GREEN)):
            gradient.setColorAt(stop, QColor(color))
        painter.setPen(QPen(QBrush(gradient), 8, Qt.SolidLine, Qt.FlatCap))
        painter.drawArc(band, 210 * 16, -240 * 16)
        step = 5 if self.maximum <= 40 else 10
        painter.setFont(_font(8))
        value = 0
        while value <= self.maximum + 1e-9:
            angle = self._angle(value)
            painter.setPen(QPen(QColor(TEXT), 2))
            painter.drawLine(_point(center, angle, radius - 10), _point(center, angle, radius - 20))
            p = _point(center, angle, radius - 32)
            painter.setPen(QColor(MUTED))
            painter.drawText(QRectF(p.x() - 15, p.y() - 8, 30, 16), Qt.AlignCenter, f"{value:g}")
            value += step
        painter.drawText(QRectF(center.x() - 30, center.y() + 0.25 * radius - 8, 60, 16), Qt.AlignCenter, self.unit)
        if self.gust is not None:
            _needle(painter, center, self._angle(self.gust), radius - 14, 3, _value_color(self.fresh, GUST_RED), 10)
        if self.speed is not None:
            _needle(painter, center, self._angle(self.speed), radius - 14, 4, _value_color(self.fresh, SPEED_BLUE), 10)
        painter.setBrush(QColor(MUTED))
        painter.drawEllipse(center, 6, 6)
        painter.setFont(_font(14, True))
        speed_text, gust_text = self.texts
        painter.setPen(QColor(_value_color(self.fresh, SPEED_BLUE)))
        painter.drawText(QRectF(0, h - 34, w / 2, 28), Qt.AlignCenter, speed_text)
        painter.setPen(QColor(_value_color(self.fresh, GUST_RED)))
        painter.drawText(QRectF(w / 2, h - 34, w / 2, 28), Qt.AlignCenter, gust_text)
        painter.end()


class PressureDialWidget(QWidget):
    def __init__(self, minimum: float = 900, maximum: float = 1040, unit: str = "hPa",
                 parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMinimumSize(230, 230)
        self.minimum, self.maximum, self.unit = minimum, maximum, unit
        self.value: Optional[float] = None
        self.fresh = True

    def set_value(self, value: Optional[float], fresh: bool) -> None:
        self.value, self.fresh = value, fresh
        self.update()

    @property
    def text(self) -> str:
        return "--" if self.value is None else f"{self.value:.1f} {self.unit}"

    @property
    def color(self) -> str:
        return _value_color(self.fresh, PRESSURE_ORANGE)

    def _angle(self, value: float) -> float:
        ratio = min(1.0, max(0.0, (value - self.minimum) / (self.maximum - self.minimum)))
        return math.radians(135 + 270 * ratio)

    def paintEvent(self, event) -> None:
        painter = _begin(self)
        w, h = self.width(), self.height()
        painter.setPen(QColor(MUTED))
        painter.setFont(_font(9, True))
        painter.drawText(QRectF(0, 2, w, 18), Qt.AlignCenter, "BAROMETRIC PRESSURE")
        radius = min(w, h - 60) / 2 - 6
        center = QPointF(w / 2, 24 + radius)
        _draw_face(painter, center, radius)
        painter.setFont(_font(8))
        for value in range(int(self.minimum), int(self.maximum) + 1, 2):
            angle = self._angle(value)
            major = value % 10 == 0
            painter.setPen(QPen(QColor(TEXT if major else MUTED), 2 if major else 1))
            painter.drawLine(_point(center, angle, radius), _point(center, angle, radius - (11 if major else 5)))
            if value % 20 == 0:
                p = _point(center, angle, radius - 28)
                painter.setPen(QColor(TEXT))
                painter.drawText(QRectF(p.x() - 18, p.y() - 8, 36, 16), Qt.AlignCenter, f"{value:g}")
        if self.value is not None:
            _needle(painter, center, self._angle(self.value), radius - 20, 4, self.color, 14)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(MUTED))
        painter.drawEllipse(center, 7, 7)
        painter.setPen(QColor(_value_color(self.fresh, TEXT)))
        painter.setFont(_font(16, True))
        painter.drawText(QRectF(0, h - 30, w, 26), Qt.AlignCenter, self.text)
        painter.end()


class VerticalScaleWidget(QWidget):
    def __init__(self, title: str, unit: str, minimum: float, maximum: float, step: float,
                 colors: tuple[str, str], bulb: bool = False, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMinimumSize(120, 260)
        self.title, self.unit = title, unit
        self.minimum, self.maximum, self.step = minimum, maximum, step
        self.colors, self.bulb = colors, bulb
        self.value: Optional[float] = None
        self.fresh = True

    def set_value(self, value: Optional[float], fresh: bool) -> None:
        self.value, self.fresh = value, fresh
        self.update()

    @property
    def text(self) -> str:
        return "--" if self.value is None else f"{self.value:.1f} {self.unit}"

    @property
    def color(self) -> str:
        return _value_color(self.fresh, TEXT)

    def paintEvent(self, event) -> None:
        painter = _begin(self)
        w, h = self.width(), self.height()
        painter.setPen(QColor(MUTED))
        painter.setFont(_font(9, True))
        painter.drawText(QRectF(0, 2, w, 20), Qt.AlignCenter, self.title)
        bulb_radius = 17 if self.bulb else 0
        tube_x, top = w / 2 - 9, 28.0
        bottom = h - 40 - 1.6 * bulb_radius
        span = self.maximum - self.minimum

        def y_of(value: float) -> float:
            return bottom - (value - self.minimum) / span * (bottom - top)

        painter.setFont(_font(8))
        value = self.minimum
        while value <= self.maximum + 1e-9:
            y = y_of(value)
            painter.setPen(QPen(QColor(MUTED), 1))
            painter.drawLine(QPointF(tube_x - 12, y), QPointF(tube_x - 4, y))
            painter.drawText(QRectF(0, y - 8, tube_x - 16, 16), Qt.AlignRight | Qt.AlignVCenter, f"{value:g}")
            value += self.step
        painter.setPen(QPen(QColor(BORDER), 1))
        painter.setBrush(QColor(FACE))
        painter.drawRoundedRect(QRectF(tube_x, top, 18, bottom - top), 9, 9)
        gradient = QLinearGradient(0, top, 0, bottom)
        gradient.setColorAt(0.0, QColor(self.colors[0]))
        gradient.setColorAt(1.0, QColor(self.colors[1]))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(gradient))
        if self.value is not None:
            level = y_of(min(self.maximum, max(self.minimum, self.value)))
            painter.drawRoundedRect(QRectF(tube_x + 3, level, 12, bottom - level), 6, 6)
        if self.bulb:
            painter.setBrush(QColor(self.colors[1]))
            painter.drawEllipse(QPointF(w / 2, bottom + 0.8 * bulb_radius), bulb_radius, bulb_radius)
        painter.setPen(QColor(self.color))
        painter.setFont(_font(15, True))
        painter.drawText(QRectF(0, h - 34, w, 30), Qt.AlignCenter, self.text)
        painter.end()


class IndicatorLight(QWidget):
    def __init__(self, label: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedHeight(20)
        self.setMinimumWidth(130)
        self.label = label
        self.color = TRACK

    def set_state(self, color: str, label: Optional[str] = None) -> None:
        self.color = color
        if label is not None:
            self.label = label
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor("#EDEDEE"), 1))
        painter.setBrush(QColor(self.color))
        painter.drawRoundedRect(QRectF(2, 5, 24, 10), 3, 3)
        painter.setPen(QColor(TEXT))
        painter.setFont(_font(9))
        painter.drawText(QRectF(32, 0, self.width() - 32, 20), Qt.AlignLeft | Qt.AlignVCenter, self.label)
        painter.end()
