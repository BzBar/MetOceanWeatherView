"""Desktop Motion page and widgets (SPEC 6.A §10, §11, §15)."""
import unittest
from datetime import datetime, timedelta, timezone

from PySide6.QtWidgets import QApplication

from motion import MotionRecord, parse_tss1_line
from motion_fixtures import GOLDEN_40, golden_times
from pyside_dashboard import MotionPage, MotionTrendWidget
from pyside_widgets import ClinometerWidget, HeaveTankWidget
from shared_model import SharedInputModel

APP = QApplication.instance() or QApplication([])
GREY, GREEN, RED = "#BFC2C6", "#76B82A", "#E21836"


def golden_model(now):
    """The 40 golden lines, shifted so the last one lands at `now`."""
    model = SharedInputModel()
    shift = now.replace(microsecond=900000) - golden_times()[-1]  # 4 whole seconds, 3 completed
    for line, t in zip(GOLDEN_40, golden_times()):
        record = parse_tss1_line(line, t + shift)
        model.publish_motion(record) if record else model.reject_motion()
    return model


def page_for(model, freshness=60.0):
    page = MotionPage(freshness)
    page.update_snapshot(model.snapshot())
    return page


class NotStartedTests(unittest.TestCase):
    def test_initial_state(self):
        page = page_for(SharedInputModel())
        self.assertEqual(page._status.text(), "Motion source: not_started")
        for key in ("pitch", "roll", "heave", "age", "updated"):
            self.assertEqual(page.values[key].text(), "N/A")
        self.assertEqual(page.values["cap437"].text(), "CAP 437: N/A")
        self.assertEqual((page.leds["settled"].label, page.leds["settled"].color), ("Sensor Settled: N/A", GREY))
        self.assertEqual((page.leds["logging"].label, page.leds["logging"].color), ("Logging Enabled: N/A", GREY))
        self.assertEqual(page.window_table.item(0, 0).text(), "N/A")
        self.assertEqual([page.cap437_table.item(0, c).text() for c in range(5)], ["N/A"] * 5)
        self.assertIsNone(page.clinometers["pitch"].value)
        self.assertIsNone(page.heave_tank.value)
        self.assertEqual(page.trends[0].points, {"pitch": [], "roll": []})
        self.assertTrue(page._error.isHidden())


class LiveTests(unittest.TestCase):
    def setUp(self):
        self.model = golden_model(datetime.now(timezone.utc))
        self.page = page_for(self.model)

    def test_readouts_and_status(self):
        p = self.page
        self.assertEqual(p._status.text(), "TSS1 Motion source: connected")
        self.assertEqual((p.values["pitch"].text(), p.values["roll"].text(), p.values["heave"].text()),
                         ("-0.41 °", "1.42 °", "0.00 m"))
        self.assertEqual(p.values["age"].text(), "0 s")
        self.assertRegex(p.values["updated"].text(), r"^\d\d:\d\d:\d\d UTC$")
        self.assertEqual((p.clinometers["pitch"].value, p.clinometers["roll"].value), (-0.41, 1.42))
        self.assertEqual(p.heave_tank.value, 0.0)
        self.assertFalse(p.clinometers["pitch"].stale)

    def test_settled_and_logging_leds(self):
        self.assertEqual((self.page.leds["settled"].label, self.page.leds["settled"].color),
                         ("Sensor Settled: Yes", GREEN))
        self.assertEqual((self.page.leds["logging"].label, self.page.leds["logging"].color),
                         ("Logging Enabled: N/A", GREY))
        record = parse_tss1_line(":013D0F  0000G 0141 -0041", datetime.now(timezone.utc))
        self.model.publish_motion(record)
        self.page.update_snapshot(self.model.snapshot())
        self.assertEqual((self.page.leds["settled"].label, self.page.leds["settled"].color),
                         ("Sensor Settled: No", RED))
        self.assertEqual(self.page.leds["logging"].label, "Logging Enabled: N/A")

    def test_window_table_then_minute_table(self):
        p = self.page
        self.assertEqual(p.minute_table.item(0, 0).text(), "N/A")
        # heave row 2 dp, pitch/roll 1 dp; pitch avg -0.4097, roll avg 1.4182 (SPEC 4.4.4)
        self.assertEqual([p.window_table.item(0, c).text() for c in range(3)], ["0.00", "0.00", "0.00"])
        self.assertEqual([p.window_table.item(1, c).text() for c in range(3)], ["-0.4", "-0.4", "-0.4"])
        self.assertEqual([p.window_table.item(2, c).text() for c in range(3)], ["1.4", "1.4", "1.4"])
        self.model.take_motion_minute(datetime.now(timezone.utc))
        p.update_snapshot(self.model.snapshot())
        self.assertEqual(p.window_table.item(0, 0).text(), "N/A")
        self.assertEqual([p.minute_table.item(2, c).text() for c in range(3)], ["1.4", "1.4", "1.4"])

    def test_error_shown(self):
        self.model.set_motion_status("error", "Port closed")
        self.page.update_snapshot(self.model.snapshot())
        self.assertEqual(self.page._error.text(), "Port closed")
        self.assertFalse(self.page._error.isHidden())
        self.assertEqual(self.page.values["pitch"].text(), "-0.41 °")

    def test_trend_points(self):
        # history holds completed seconds only: 3 of the 4 seconds in the golden run
        points = self.page.trends[0].series_points("pitch")
        self.assertEqual(len(points), 1)
        self.assertEqual([v for _, v in points[0]], [-0.41, -0.41, -0.41])
        self.assertEqual(len(self.page.trends[1].points["heave"]), 3)

    def test_page_renders_offscreen(self):
        self.page.resize(1400, 850)
        self.assertFalse(self.page.grab().isNull())


class StaleTests(unittest.TestCase):
    def test_stale_with_latest(self):
        page = page_for(golden_model(datetime.now(timezone.utc) - timedelta(seconds=120)), freshness=60.0)
        self.assertTrue(page._status.text().endswith(" (STALE)"))
        self.assertIn("STALE", page._status.text())
        self.assertEqual(page.values["pitch"].text(), "-0.41 °")
        self.assertTrue(page.clinometers["pitch"].stale and page.heave_tank.stale)


class Cap437Tests(unittest.TestCase):
    def test_title_and_cell_order(self):
        model = SharedInputModel()
        start = datetime.now(timezone.utc) - timedelta(seconds=66)
        for s in range(67):  # 67 seconds -> 66 closed cells -> 1.1 minutes
            roll, pitch = (-3.25, 1.5) if s == 10 else (2.5, -4.75) if s == 20 else (0.0, 0.0)
            model.publish_motion(MotionRecord(heave=-0.375 if s == 5 else 0.1, pitch=pitch, roll=roll,
                                              settled=True, received_at=start + timedelta(seconds=s)))
        page = page_for(model)
        self.assertEqual(page.cap437_title.text(), "CAP 437 (Max over last 1.1 mins)")
        self.assertIs(page.values["cap437"], page.cap437_title)
        self.assertEqual([page.cap437_table.horizontalHeaderItem(c).text() for c in range(5)],
                         ["ROLL PORT", "ROLL STBD", "PITCH UP", "PITCH DOWN", "HEAVE"])
        self.assertEqual([page.cap437_table.item(0, c).text() for c in range(5)],
                         ["-3.2°", "2.5°", "1.5°", "-4.8°", "0.38 m"])


class TrendWidgetTests(unittest.TestCase):
    def test_gap_splitting_and_none_values(self):
        trend = MotionTrendWidget("°", [("pitch", "Pitch", "#E21836")], "Previous Sixty Seconds")
        t = datetime(2026, 1, 1, tzinfo=timezone.utc)
        times = [t, t + timedelta(seconds=1), t + timedelta(seconds=5), t + timedelta(seconds=6),
                 t + timedelta(seconds=7)]
        values = [1.0, 2.0, 3.0, None, 4.0]
        trend.set_history([{"time": x.isoformat(), "pitch": v} for x, v in zip(times, values)])
        ts = t.timestamp()
        self.assertEqual(trend.points["pitch"], [(ts, 1.0), (ts + 1, 2.0), (ts + 5, 3.0), (ts + 7, 4.0)])
        self.assertEqual(trend.series_points("pitch"),
                         [[(ts, 1.0), (ts + 1, 2.0)], [(ts + 5, 3.0)], [(ts + 7, 4.0)]])
        trend.resize(500, 200)
        self.assertFalse(trend.grab().isNull())


class GaugeTests(unittest.TestCase):
    def test_value_and_render(self):
        for gauge in (ClinometerWidget("Pitch Clinometer", color="#E21836"), HeaveTankWidget("Heave")):
            self.assertIsNone(gauge.value)
            gauge.set_value(-1.25, True)
            self.assertEqual((gauge.value, gauge.stale), (-1.25, True))
            gauge.resize(220, 220)
            self.assertFalse(gauge.grab().isNull())


if __name__ == "__main__":
    unittest.main()
