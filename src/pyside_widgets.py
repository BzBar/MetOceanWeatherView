"""Shared marine QPainter gauges for the desktop Tide and Motion tabs (SPEC 6.A §8, §10 "PW widgets")."""
from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from met_widgets import _begin, _font, _point

MARINE_BACKGROUND = "#FFFFFF"
MARINE_BORDER = "#8C8F93"
MARINE_TEXT = "#397BFF"
MARINE_MUTED = "#6B6D6F"
MARINE_GREEN = "#769231"
MARINE_AMBER = "#FAAB18"
MARINE_RED = "#FA788B"


def status_color(value: Optional[float], fresh: bool) -> str:
    if value is None:
        return MARINE_AMBER if fresh else MARINE_RED
    return MARINE_GREEN if fresh else MARINE_AMBER


def _draw_title(painter: QPainter, widget: QWidget, title: str) -> None:
    painter.setPen(QColor(MARINE_MUTED))
    painter.setFont(_font(9, True))
    painter.drawText(QRectF(0, 4, widget.width(), 20), Qt.AlignCenter, title)


def _draw_readout(painter: QPainter, widget: QWidget, text: str, color: str = MARINE_TEXT) -> None:
    painter.setPen(QColor(color))
    painter.setFont(_font(15, True))
    painter.drawText(QRectF(0, widget.height() - 38, widget.width(), 30), Qt.AlignCenter, text)


class _MarineGauge(QWidget):
    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.value: Optional[float] = None
        self.unit: Optional[str] = None
        self.fresh = True

    def set_value(self, value: Optional[float], unit: Optional[str] = None, fresh: bool = True) -> None:
        self.value, self.unit, self.fresh = value, unit, fresh
        self.update()

    @property
    def color(self) -> str:
        return status_color(self.value, self.fresh)


class WaterLevelGaugeWidget(_MarineGauge):
    """Depth below Chart Datum, positive down."""

    def __init__(self, sensor_depth: Optional[float], parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMinimumSize(220, 300)
        self.sensor_depth = sensor_depth

    @property
    def surface(self) -> Optional[float]:
        # [I] source comment: TideWave.vi slide is depth below CD (15..-5 m); surface formula inferred.
        if self.value is None or self.sensor_depth is None:
            return None
        return self.sensor_depth - self.value

    @property
    def text(self) -> str:
        return "--" if self.value is None else f"Depth {self.value:.3f} {self.unit or ''}".rstrip()

    @property
    def surface_text(self) -> str:
        s = self.surface
        return "" if s is None else f"Surface {abs(s):.2f} m {'above' if s < 0 else 'below'} CD"

    def paintEvent(self, event) -> None:
        painter = _begin(self)
        w, h = self.width(), self.height()
        _draw_title(painter, self, "WATER LEVEL / CHART DATUM")
        points = [v for v in (-5, 15, self.surface, self.sensor_depth) if v is not None]
        low = 5 * math.floor((min(points) - 1) / 5)
        high = 5 * math.ceil((max(points) + 1) / 5)
        col = QRectF(0.30 * w, 34, 34, h - 80)

        def y_of(depth: float) -> float:
            return col.top() + (depth - low) / (high - low) * col.height()

        painter.setPen(QPen(QColor(MARINE_BORDER), 2))
        painter.setBrush(QColor(MARINE_BACKGROUND))
        painter.drawRoundedRect(col, 8, 8)
        surface = self.surface
        if surface is not None:
            top = y_of(min(high, max(low, surface)))
            gradient = QLinearGradient(0, top, 0, col.bottom())
            gradient.setColorAt(0.0, QColor("#009DD9"))
            gradient.setColorAt(1.0, QColor("#0B2D71"))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(gradient))
            painter.drawRoundedRect(QRectF(col.left() + 2, top, col.width() - 4, col.bottom() - top - 2), 6, 6)
            painter.setPen(QPen(QColor("#0066B2"), 2))
            painter.drawLine(QPointF(col.left(), top), QPointF(col.right(), top))
            painter.setFont(_font(9))
            painter.drawText(QRectF(col.right() + 14, top - 22, w - col.right() - 14, 16),
                             Qt.AlignLeft | Qt.AlignVCenter, self.surface_text)
        painter.setFont(_font(8))
        for depth in range(int(low), int(high) + 1):
            y = y_of(depth)
            major = depth % 5 == 0
            painter.setPen(QPen(QColor(MARINE_MUTED), 1))
            painter.drawLine(QPointF(col.left() - (10 if major else 5), y), QPointF(col.left(), y))
            if major:
                painter.drawText(QRectF(0, y - 8, col.left() - 14, 16), Qt.AlignRight | Qt.AlignVCenter, f"{depth}")
        datum = y_of(0)
        painter.setPen(QPen(QColor(MARINE_AMBER), 1.5, Qt.DashLine))
        painter.drawLine(QPointF(col.left() - 12, datum), QPointF(col.right() + 12, datum))
        painter.setFont(_font(9, True))
        painter.drawText(QRectF(col.right() + 14, datum - 8, w - col.right() - 14, 16),
                         Qt.AlignLeft | Qt.AlignVCenter, "Chart Datum")
        if self.sensor_depth is not None:
            y = y_of(self.sensor_depth)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#003653"))
            painter.drawRoundedRect(QRectF(col.left() - 4, y - 6, col.width() + 8, 12), 4, 4)
            painter.setBrush(QColor(MARINE_GREEN if self.fresh else MARINE_AMBER))
            painter.drawEllipse(QPointF(col.center().x(), y), 3, 3)
            painter.setPen(QColor(MARINE_TEXT))
            painter.setFont(_font(9))
            painter.drawText(QRectF(col.right() + 14, y - 8, w - col.right() - 14, 16),
                             Qt.AlignLeft | Qt.AlignVCenter, f"Sensor {self.sensor_depth:.1f} m below CD")
        _draw_readout(painter, self, self.text, self.color)
        painter.end()


class ScaledThermometerWidget(_MarineGauge):
    def __init__(self, title: str, minimum: float, maximum: float, step: float, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMinimumSize(160, 300)
        self.title, self.minimum, self.maximum, self.step = title, minimum, maximum, step

    @property
    def text(self) -> str:
        return "--" if self.value is None else f"{self.value:.2f} °C"

    def paintEvent(self, event) -> None:
        painter = _begin(self)
        w, h = self.width(), self.height()
        _draw_title(painter, self, self.title)
        radius, tube_w, top = 20, 22, 38.0
        tube_x = w / 2 - tube_w / 2
        bottom = h - 48 - 1.6 * radius
        bulb = QPointF(w / 2, bottom + 0.8 * radius)

        def y_of(value: float) -> float:
            return bottom - (value - self.minimum) / (self.maximum - self.minimum) * (bottom - top)

        painter.setFont(_font(8))
        value = self.minimum
        while value <= self.maximum + 1e-9:
            y = y_of(value)
            painter.setPen(QPen(QColor(MARINE_MUTED), 1))
            painter.drawLine(QPointF(tube_x - 10, y), QPointF(tube_x - 3, y))
            painter.drawText(QRectF(0, y - 8, tube_x - 14, 16), Qt.AlignRight | Qt.AlignVCenter, f"{value:g}")
            value += self.step
        painter.setPen(QPen(QColor(MARINE_BORDER), 2))
        painter.setBrush(QColor(MARINE_BACKGROUND))
        painter.drawRoundedRect(QRectF(tube_x, top, tube_w, bottom - top + radius), tube_w / 2, tube_w / 2)
        painter.drawEllipse(bulb, radius, radius)
        gradient = QLinearGradient(0, top, 0, bulb.y() + radius)
        gradient.setColorAt(0.0, QColor("#E5601F"))
        gradient.setColorAt(1.0, QColor("#E21836"))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(gradient))
        if self.value is not None:
            level = y_of(min(self.maximum, max(self.minimum, self.value)))
            painter.drawRoundedRect(QRectF(tube_x + 4, level, tube_w - 8, bulb.y() - level), 7, 7)
            painter.drawEllipse(bulb, radius - 4, radius - 4)
            painter.setPen(QPen(QColor(MARINE_TEXT), 2))
            painter.drawLine(QPointF(tube_x + tube_w + 2, level), QPointF(tube_x + tube_w + 10, level))
        _draw_readout(painter, self, self.text, self.color)
        painter.end()


class NeedleGaugeWidget(_MarineGauge):
    def __init__(self, title: str, unit: str, minimum: float, maximum: float, major_step: float,
                 minor_step: float, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMinimumSize(300, 240)
        self.title, self.default_unit = title, unit
        self.minimum, self.maximum, self.major_step, self.minor_step = minimum, maximum, major_step, minor_step

    @property
    def text(self) -> str:
        return "--" if self.value is None else f"{self.value:.3f} {self.unit or self.default_unit}"

    def _ratio(self, value: float) -> float:
        return min(1.0, max(0.0, (value - self.minimum) / (self.maximum - self.minimum)))

    def _angle(self, value: float) -> float:
        """Maths angle (counter-clockwise, y up)."""
        return math.radians(210 - 240 * self._ratio(value))

    def paintEvent(self, event) -> None:
        painter = _begin(self)
        w, h = self.width(), self.height()
        _draw_title(painter, self, self.title)
        radius = max(20.0, min(w / 2 - 24, (h - 80) / 1.5))
        center = QPointF(w / 2, 34 + radius)
        band = QRectF(center.x() - radius, center.y() - radius, 2 * radius, 2 * radius)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor("#DBDCDD"), 14, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(band, 210 * 16, -240 * 16)
        if self.value is not None:
            gradient = QLinearGradient(band.topLeft(), band.topRight())
            gradient.setColorAt(0.0, QColor("#00B2BD"))
            gradient.setColorAt(1.0, QColor("#00708C"))
            painter.setPen(QPen(QBrush(gradient), 14, Qt.SolidLine, Qt.RoundCap))
            painter.drawArc(band, 210 * 16, int(-240 * 16 * self._ratio(self.value)))

        def screen(angle: float, distance: float) -> QPointF:
            return _point(center, -angle, distance)  # y down on screen

        value = self.minimum
        while value <= self.maximum + 1e-9:
            angle = self._angle(value)
            painter.setPen(QPen(QColor(MARINE_BORDER), 1))
            painter.drawLine(screen(angle, radius - 10), screen(angle, radius - 16))
            value += self.minor_step
        painter.setFont(_font(8))
        value = self.minimum
        while value <= self.maximum + 1e-9:
            angle = self._angle(value)
            painter.setPen(QPen(QColor(MARINE_MUTED), 2))
            painter.drawLine(screen(angle, radius - 10), screen(angle, radius - 22))
            p = screen(angle, radius - 34)
            painter.setPen(QColor(MARINE_TEXT))
            painter.drawText(QRectF(p.x() - 15, p.y() - 8, 30, 16), Qt.AlignCenter, f"{value:g}")
            value += self.major_step
        if self.value is not None:
            angle = self._angle(self.value)
            tip = screen(angle, radius - 18)
            normal = screen(angle + math.pi / 2, 5) - center
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(MARINE_RED))
            painter.drawPolygon(QPolygonF([tip, center + normal, center - normal]))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#0B2D71"))
        painter.drawEllipse(center, 7, 7)
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(center, 3, 3)
        _draw_readout(painter, self, self.text, self.color)
        painter.end()


class _MotionGauge(QWidget):
    def __init__(self, title: str, limit: float, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.title, self.limit = title, limit
        self.value: Optional[float] = None
        self.stale = False

    def set_value(self, value: Optional[float], stale: bool = False) -> None:
        self.value, self.stale = value, stale
        self.update()

    def _clamped(self) -> float:
        return max(-self.limit, min(self.limit, self.value))


class ClinometerWidget(_MotionGauge):
    """Lower-half dial: 0 points straight down, minus left, plus right; ±limit maps to ±90°."""

    def __init__(self, title: str, limit: float = 20.0, color: str = "#E21836", parent: Optional[QWidget] = None):
        super().__init__(title, limit, parent)
        self.setMinimumSize(200, 200)
        self.color = color

    def _direction(self, value: float) -> QPointF:
        angle = max(-1.0, min(1.0, value / self.limit)) * math.pi / 2
        return QPointF(math.sin(angle), math.cos(angle))

    def paintEvent(self, event) -> None:
        painter = _begin(self)
        center = QPointF(self.width() / 2, self.height() / 2)
        radius = min(self.width(), self.height()) / 2 - 8
        gradient = QLinearGradient(0, center.y() - radius, 0, center.y() + radius)
        gradient.setColorAt(0.0, QColor("#FFFFFF"))
        gradient.setColorAt(1.0, QColor("#E6E8EB"))
        painter.setPen(QPen(QColor("#C9CCD0"), 3))
        painter.setBrush(QBrush(gradient))
        painter.drawEllipse(center, radius, radius)
        painter.setPen(QColor("#0B2D71"))
        painter.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        painter.drawText(QRectF(0, center.y() - 0.62 * radius - 10, self.width(), 20), Qt.AlignCenter, self.title)
        painter.setFont(_font(8))
        step = self.limit / 10
        for index in range(-10, 11):
            d = self._direction(index * step)
            major = index % 5 == 0
            length = 16 if major else 9
            painter.setPen(QPen(QColor("#6B6D6F" if major else "#8C8F93"), 2 if major else 1))
            painter.drawLine(center + d * radius, center + d * (radius - length))
            if major:
                p = center + d * (radius - 30)
                painter.setPen(QColor("#0B2D71"))
                painter.drawText(QRectF(p.x() - 15, p.y() - 8, 30, 16), Qt.AlignCenter, f"{index * step:g}")
        if self.value is not None:
            d = self._direction(self.value)
            normal = QPointF(-d.y(), d.x()) * 4
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(MARINE_AMBER if self.stale else self.color))
            painter.drawPolygon(QPolygonF([center + d * (radius - 22), center + normal, center - normal]))
        painter.setPen(QPen(QColor("#FFFFFF"), 2))
        painter.setBrush(QColor("#6B6D6F"))
        painter.drawEllipse(center, 7, 7)
        painter.end()


class HeaveTankWidget(_MotionGauge):
    def __init__(self, title: str = "Heave", limit: float = 2.0, parent: Optional[QWidget] = None):
        super().__init__(title, limit, parent)
        self.setMinimumSize(170, 200)

    def paintEvent(self, event) -> None:
        painter = _begin(self)
        tank = QRectF(36, 8, self.width() - 48, self.height() - 16)

        def y_of(value: float) -> float:
            return tank.bottom() - (value + self.limit) / (2 * self.limit) * tank.height()

        painter.setPen(QPen(QColor("#C9CCD0"), 2))
        painter.setBrush(QColor("#EEF1F8"))
        painter.drawRoundedRect(tank, 8, 8)
        if self.value is not None:
            top = y_of(self._clamped())
            gradient = QLinearGradient(0, top, 0, tank.bottom())
            gradient.setColorAt(0.0, QColor(MARINE_AMBER if self.stale else "#2F6BFF"))
            gradient.setColorAt(1.0, QColor("#0B2D71"))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(gradient))
            painter.drawRoundedRect(QRectF(tank.left(), top, tank.width(), tank.bottom() - top), 6, 6)
        painter.setPen(QPen(QColor("#0B2D71"), 1.5, Qt.DashLine))
        painter.drawLine(QPointF(tank.left(), y_of(0)), QPointF(tank.right(), y_of(0)))
        painter.setFont(_font(8))
        painter.setPen(QColor(MARINE_MUTED))
        for value in range(-int(self.limit), int(self.limit) + 1):
            y = y_of(value)
            painter.drawLine(QPointF(tank.left() - 6, y), QPointF(tank.left(), y))
            painter.drawText(QRectF(0, y - 8, tank.left() - 8, 16), Qt.AlignRight | Qt.AlignVCenter, f"{value}")
        painter.setPen(QColor("#0B2D71"))
        painter.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        painter.drawText(QRectF(tank.left(), tank.top() + 4, tank.width(), 18), Qt.AlignCenter, self.title)
        painter.end()
