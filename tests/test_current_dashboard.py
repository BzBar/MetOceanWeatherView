"""Desktop Current page and widgets (SPEC 6.A §9, §11, §15)."""
import unittest
from datetime import datetime, timedelta, timezone

from PySide6.QtWidgets import QApplication

from adcp_fixtures import GOLDEN_FRAME
from current_adcp import DataFormat, awac_layout, build_display, derive_setup, make_parser, parse_awac
from current_widgets import depth_axis_max, depth_caption, history_series, speed_axis_max
from pyside_dashboard import CurrentPage
from shared_model import SharedInputModel

APP = QApplication.instance() or QApplication([])

AT = datetime(2026, 11, 3, 8, 0, 5, tzinfo=timezone.utc)
CONT_HEADER = "  AQD    2026   11    3    8    0    1    1234"  # temp 12.34, 08:00:01
SETUP4 = derive_setup(1.0, 1.0, 1.0, 4)  # first bin depth 3 m
GOLDEN_SETUP = derive_setup(6.8, 2.0, 2.0, 30)


def continental_record():
    lines = [CONT_HEADER.ljust(47)] + ["%3d%7d%5d" % (i + 1, 100 * (i + 1), 900 * i) for i in range(4)]
    return make_parser(DataFormat.CONTINENTAL)("".join(line + "\n" for line in lines).encode("ascii"), SETUP4)


def continental_model():
    model = SharedInputModel()
    record = continental_record()
    model.publish_current(record, build_display(record, SETUP4), AT)
    return model


class HelperTests(unittest.TestCase):
    def test_speed_axis_max(self):
        self.assertEqual(speed_axis_max([0.4, None, 1.9]), 2.0)
        self.assertEqual(speed_axis_max([2.4]), 3.0)
        self.assertEqual(speed_axis_max([]), 2.0)

    def test_depth_axis_max(self):
        self.assertEqual(depth_axis_max([3, 67]), 70)
        self.assertEqual(depth_axis_max([]), 10)

    def test_depth_caption(self):
        self.assertEqual(depth_caption(23.4), "23m below CD")
        self.assertEqual(depth_caption(None), "-- below CD")

    def test_history_series(self):
        history = ((100.0, 0.1, 10.0, 0.2, 20.0, 0.3, 30.0),)
        self.assertEqual(history_series(history, "deepest"), [(100.0, 0.1, 10.0)])
        self.assertEqual(history_series(history, "middle"), [(100.0, 0.2, 20.0)])
        self.assertEqual(history_series(history, "surface"), [(100.0, 0.3, 30.0)])


class CurrentPageTests(unittest.TestCase):
    def test_not_started(self):
        page = CurrentPage()
        self.assertEqual(page._status.text(), "Waiting for Current source")
        page.update_snapshot(SharedInputModel().snapshot())
        self.assertEqual(page._status.text(), "Current source: not_started")
        self.assertEqual(page._table.rowCount(), 0)
        self.assertEqual(page._footer.text(), "Current Profile: no record")
        self.assertTrue(page._error.isHidden())

    def test_record_fills_rows_status_footer(self):
        page = CurrentPage()
        page.update_snapshot(continental_model().snapshot())
        self.assertEqual(page._table.rowCount(), 4)
        self.assertEqual(page._table.item(0, 0).text(), "3m")
        self.assertEqual(page._table.item(0, 0).foreground().color().name().upper(), "#E020E0")
        self.assertEqual(page._table.item(1, 1).foreground().color().name().upper(), "#F28C00")
        self.assertEqual(page._table.item(3, 2).foreground().color().name().upper(), "#8A8AC8")
        self.assertIn("CONTINENTAL", page._status.text())
        self.assertIn("12.34", page._status.text())
        self.assertEqual(page._status.text(), "CONTINENTAL · source connected · received 08:00:05 UTC"
                                              " · Water Temperature 12.34 °C")
        self.assertTrue(page._footer.text().startswith("Current Profile at 08:00:01"))
        self.assertEqual(page._footer.text(), "Current Profile at 08:00:01 03-Nov-2026")
        self.assertTrue(page._error.isHidden())

    def test_error_is_shown_and_data_stays(self):
        model = continental_model()
        model.set_current_status("error", "Checksum Error")
        page = CurrentPage()
        page.update_snapshot(model.snapshot())
        self.assertFalse(page._error.isHidden())
        self.assertEqual(page._error.text(), "Last frame problem: Checksum Error")
        self.assertEqual(page._table.rowCount(), 4)

    def test_received_at_footer_when_no_record_time(self):
        record = parse_awac(GOLDEN_FRAME, GOLDEN_SETUP, awac_layout(30))
        from dataclasses import replace
        record = replace(record, record_time=None)
        model = SharedInputModel()
        model.publish_current(record, build_display(record, GOLDEN_SETUP), AT)
        page = CurrentPage()
        page.update_snapshot(model.snapshot())
        self.assertEqual(page._footer.text(), "Current Profile at 08:00:05 03-Nov-2026 UTC")

    def test_awac_golden_profile_renders(self):
        record = parse_awac(GOLDEN_FRAME, GOLDEN_SETUP, awac_layout(30))
        display = build_display(record, GOLDEN_SETUP)
        model = SharedInputModel()
        for i in range(3):
            model.publish_current(record, display, AT + timedelta(minutes=10 * i))
        page = CurrentPage()
        page.resize(1500, 950)
        page.update_snapshot(model.snapshot())
        self.assertEqual(page._table.rowCount(), len(display.grid))
        self.assertEqual(tuple(page._table.item(0, c).text() for c in range(3)), display.grid[0])
        self.assertEqual(len(page._trends[0].samples), 3)
        self.assertFalse(page.grab().isNull())

    def test_empty_page_grabs(self):
        page = CurrentPage()
        page.resize(600, 900)
        page.update_snapshot(SharedInputModel().snapshot())
        self.assertFalse(page.grab().isNull())


if __name__ == "__main__":
    unittest.main()
