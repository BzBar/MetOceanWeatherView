"""Desktop Wave + Tide pages and shared marine widgets (SPEC 6.A §7, §8, §11, §13, §15)."""
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PySide6.QtWidgets import QApplication

from pyside_dashboard import DirectionalRoseWidget, TidePage, WaveMetricCard, WavePage, WaveTrendWidget
from pyside_widgets import (NeedleGaugeWidget, ScaledThermometerWidget, WaterLevelGaugeWidget, status_color)
from shared_model import SharedInputModel
from wave_tide import MidasDWRParser, WaveTideField, WaveTideRecord

APP = QApplication.instance() or QApplication([])

SVF = Path(__file__).resolve().parents[1] / "data" / "MidasDWR_261102102133_SVF.txt"
AT = datetime(2026, 11, 2, 10, 22, tzinfo=timezone.utc)


def svf_snapshot(stop_after=None):
    """Replays the SVF file; stop_after=2 keeps only TIDE_A/BLOCK_A."""
    parser, model, count = MidasDWRParser(), SharedInputModel(), 0
    with open(SVF, newline="") as f:
        for i, line in enumerate(f):
            record = parser.parse_line(line, AT + timedelta(minutes=i))
            if record is not None and (stop_after is None or count < stop_after):
                model.publish_wave_tide(record)
                count += 1
    return model.snapshot()


def fmt(v):
    return f"{v:.3f}".rstrip("0").rstrip(".")


def heading_only_snapshot():
    """Wave record with a sensor heading but no wave direction fields."""
    record = WaveTideRecord("wave", "MidasDWR", AT, (WaveTideField("SigWaveHeight", 0.5, "m"),
                                                     WaveTideField("SensorHeading", 110.2, "Deg"),
                                                     WaveTideField("D", 110.2, None)))
    model = SharedInputModel()
    model.publish_wave_tide(record)
    return model.snapshot()


class WaveMetricCardTest(unittest.TestCase):
    def test_formatting(self):
        card = WaveMetricCard("Significant Wave Height (Hs)", "source value")
        self.assertEqual((card.title.text(), card.value.text(), card.unit.text()),
                         ("SIGNIFICANT WAVE HEIGHT (HS)", "--", "source value"))
        self.assertEqual(card.objectName(), "waveMetricCard")
        card.set_value(1.5, "m")
        self.assertEqual((card.value.text(), card.unit.text()), ("1.5", "m"))
        card.set_value(2.0, None)
        self.assertEqual((card.value.text(), card.unit.text()), ("2", "source unit unavailable"))
        card.set_value(None, None)
        self.assertEqual(card.value.text(), "N/A")
        self.assertEqual(WaveMetricCard("x", "", compact=True).objectName(), "waveMetricCardCompact")


class WavePageTest(unittest.TestCase):
    def test_empty_state(self):
        page = WavePage()
        page.update_snapshot(SharedInputModel().snapshot())
        self.assertEqual(page._state.text(), "Waiting for wave record")
        self.assertEqual(page._cards["Hs"].value.text(), "--")
        self.assertEqual(page._cards["Hs"].unit.text(), "source value")
        self.assertEqual(page._current_legend.text(), "Current vector unavailable")
        self.assertEqual(len(page._detail_cards), 9)
        self.assertNotIn("Significant Wave Height (Hs)", page._detail_cards)
        self.assertFalse(page.grab().isNull())

    def test_block_b_values(self):
        snapshot = svf_snapshot()
        record = snapshot.wave_tide.latest_wave
        page = WavePage()
        page.update_snapshot(snapshot)
        self.assertEqual(page._cards["Hs"].value.text(), fmt(record.value("SigWaveHeight")))
        self.assertEqual(page._cards["Hmax"].value.text(), fmt(record.value("MaxWaveHeight")))
        self.assertEqual(page._cards["Hs"].unit.text(), "m")
        self.assertEqual(page._detail_cards["Peak Direction"].value.text(), "129.2")
        self.assertEqual(page._detail_cards["Peak Frequency"].value.text(), "0.227")
        self.assertEqual(page._detail_cards["Peak Frequency"].unit.text(), "Hz")
        self.assertEqual(page._detail_cards["Mean Period (T1)"].unit.text(), "sec")
        self.assertEqual(page._state.text(), "MidasDWR · latest wave record at 10:39:00 UTC · source connected")
        # TIDE_B: D=112.8 U=0.034 V=0.036 (MIDAS current is on tide lines).
        self.assertEqual(page._current_legend.text(),
                         "Current Speed: 0.096 kts   Current Direction: 159.4°\n"
                         "Sensor Heading: 112.8°   Mean X Velocity: 0.034 m/s   Mean Y Velocity: 0.036 m/s")
        self.assertEqual(page._wave_rose.samples[-1][0], 129.2)
        self.assertEqual(len(page._trend.records), 2)
        page.resize(1400, 900)
        self.assertFalse(page.grab().isNull())

    def test_missing_direction_is_na_and_heading_never_used(self):
        page = WavePage()
        page.update_snapshot(heading_only_snapshot())
        for label in ("Peak Direction", "Peak Frequency", "Mean Direction"):
            self.assertEqual(page._detail_cards[label].value.text(), "N/A", label)
            self.assertEqual(page._detail_cards[label].unit.text(), "source unit unavailable")
        self.assertEqual(page._cards["Hmax"].value.text(), "N/A")
        self.assertIsNone(page._wave_rose.samples[-1][0])
        self.assertEqual(page._current_legend.text(), "Current vector unavailable for this source record")
        self.assertFalse(page.grab().isNull())

    def test_responsive_columns(self):
        page = WavePage()

        def columns(grid):
            return 1 + max(grid.getItemPosition(i)[1] for i in range(grid.count()))

        for width, metric, detail, plot in ((1200, 2, 4, 2), (900, 2, 3, 2), (800, 2, 3, 1), (500, 1, 2, 1),
                                            (400, 1, 1, 1)):
            page._resize_layouts(width)
            self.assertEqual((columns(page._metric_grid), columns(page._detail_grid), columns(page._plot_grid)),
                             (metric, detail, plot), width)


class RoseAndTrendTest(unittest.TestCase):
    def test_nice_ceiling(self):
        rose = DirectionalRoseWidget()
        self.assertEqual([rose._nice_ceiling(v) for v in (0, -1, 0.7, 1.1, 2.2, 3, 7, 0.976)],
                         [1.0, 1.0, 1.0, 2.0, 2.5, 5.0, 10.0, 1.0])

    def test_modes_render(self):
        snapshot = svf_snapshot()
        wave = DirectionalRoseWidget()
        wave.set_wave_records(snapshot.wave_tide.wave_history)
        self.assertEqual(wave._scale_max, 2.0)  # max Hmax over history ~1.2 m
        current = DirectionalRoseWidget()
        current.set_current_records(snapshot.wave_tide.tide_history)
        self.assertAlmostEqual(current.samples[-1][0], 159.43, delta=0.01)
        self.assertEqual(current._scale_max, 0.1)
        trend = WaveTrendWidget()
        trend.set_records(snapshot.wave_tide.wave_history)
        for widget in (wave, current, trend, DirectionalRoseWidget(), WaveTrendWidget()):
            widget.resize(500, 400)
            self.assertFalse(widget.grab().isNull())


class TidePageTest(unittest.TestCase):
    def rows(self, page):
        return [tuple(page._table.item(r, c).text() if page._table.item(r, c) else "" for c in range(3))
                for r in range(8)]

    def test_empty_state(self):
        page = TidePage(12.5)
        page.update_snapshot(SharedInputModel().snapshot())
        self.assertEqual(page.sensor_depth, 12.5)
        self.assertEqual(page._status.text(), "Waiting for tide record")
        self.assertEqual([page._table.horizontalHeaderItem(c).text() for c in range(3)], ["Parameter", "Value", "Unit"])
        self.assertEqual(page._table.minimumHeight(), 292)
        self.assertEqual(page.water_level.text, "--")
        self.assertFalse(page.grab().isNull())

    def test_tide_a_table(self):
        page = TidePage(None)
        page.update_snapshot(svf_snapshot(stop_after=2))
        self.assertEqual(page._status.text(), "MidasDWR · tide source connected")
        self.assertEqual(page._title.text(), "TIDE DATA AT 10:22:00 02-Nov-2026 UTC")
        self.assertEqual(self.rows(page), [
            ("Mean Water Level (p)", "16.821", "m"),
            ("Depth Standard Deviation (pd)", "0.031", "m"),
            ("Mean Temperature (T)", "29.756", "°C"),
            ("Temperature Standard Deviation (Td)", "0.006", "°C"),
            ("Mean Conductivity (C)", "", ""),
            ("Conductivity Standard Deviation (Cd)", "", ""),
            ("Mean Turbidity (O)", "", ""),
            ("Turbidity Standard Deviation (Od)", "", ""),
        ])
        self.assertEqual(page.water_level.text, "Depth 16.821 m")
        self.assertEqual(page.temperature.text, "29.76 °C")
        self.assertEqual(page.conductivity.text, "--")
        self.assertFalse(page.grab().isNull())

    def test_responsive_grid(self):
        page = TidePage(10.0)
        page._resize_grid(1300)
        self.assertEqual(page._panels.getItemPosition(page._panels.indexOf(page.table_panel))[:2], (0, 0))
        self.assertEqual(page._panels.getItemPosition(page._panels.indexOf(page.gauge_panel))[:2], (0, 1))
        page._resize_grid(1000)
        self.assertEqual(page._panels.getItemPosition(page._panels.indexOf(page.gauge_panel))[:2], (0, 0))
        self.assertEqual(page._panels.getItemPosition(page._panels.indexOf(page.table_panel))[:2], (1, 0))


class MarineWidgetTest(unittest.TestCase):
    def test_status_color(self):
        self.assertEqual([status_color(None, True), status_color(None, False), status_color(1.0, True),
                          status_color(1.0, False)], ["#FAAB18", "#FA788B", "#769231", "#FAAB18"])

    def test_readouts_and_render(self):
        level = WaterLevelGaugeWidget(10.0)
        level.set_value(9.5, "m", True)
        self.assertEqual(level.text, "Depth 9.500 m")
        self.assertEqual(level.surface_text, "Surface 0.50 m below CD")
        level.set_value(12.0, "m", False)
        self.assertEqual(level.surface_text, "Surface 2.00 m above CD")
        self.assertEqual(level.color, "#FAAB18")
        thermo = ScaledThermometerWidget("TEMPERATURE (°C)", 0, 40, 5)
        thermo.set_value(29.756, "°C", True)
        self.assertEqual(thermo.text, "29.76 °C")
        needle = NeedleGaugeWidget("CONDUCTIVITY (mS/cm)", "mS/cm", 0, 60, 10, 2)
        self.assertEqual(needle.text, "--")
        needle.set_value(45.0, "mS/cm", True)
        self.assertEqual(needle.text, "45.000 mS/cm")
        for widget in (level, thermo, needle, WaterLevelGaugeWidget(None)):
            self.assertFalse(widget.grab().isNull())


if __name__ == "__main__":
    unittest.main()
