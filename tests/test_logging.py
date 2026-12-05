"""MessageLogger / RawLogFile tests (SPEC 3.3)."""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from message_logger import MessageLogger
from raw_log_file import RawLogFile


class MessageLoggerTests(unittest.TestCase):
    def test_ndjson_lines_exact(self):
        with tempfile.TemporaryDirectory() as d:
            cap = Path(d) / "data" / "capture"
            log = MessageLogger(cap)
            t = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
            log.log_raw_message("a°b \"q\"\r\n", t)
            log.log_transport("connected", occurred_at=t)
            log.log_transport("error", "bad port", occurred_at=t)
            text = (cap / "raw-messages.ndjson").read_bytes().decode("ascii")
        self.assertEqual(text,
            '{"event_type":"raw_message","received_at_utc":"2026-01-02T03:04:05+00:00",'
            '"raw_message":"a\\u00b0b \\"q\\"\\r\\n"}\n'
            '{"event_type":"transport","occurred_at_utc":"2026-01-02T03:04:05+00:00","state":"connected"}\n'
            '{"event_type":"transport","occurred_at_utc":"2026-01-02T03:04:05+00:00","state":"error",'
            '"detail":"bad port"}\n')

    def test_non_utc_time_converted(self):
        with tempfile.TemporaryDirectory() as d:
            log = MessageLogger(d)
            log.log_raw_message("x", datetime(2026, 1, 2, 5, 0, tzinfo=timezone(timedelta(hours=2))))
            self.assertIn('"2026-01-02T03:00:00+00:00"', (Path(d) / "raw-messages.ndjson").read_text())


class RawLogFileTests(unittest.TestCase):
    def test_name_crlf_and_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            f = RawLogFile("RMYoung", "Met_Source", directory=d, now=lambda: datetime(2026, 1, 2, 3, 4, 5))
            f.write("a")
            f.write("b\n")
            f.write("c\r\n")
            f.write_bytes(b"\xa5\x20\x0d")
            f.close()
            p = Path(d) / "RMYoung_260102030405.txt"
            self.assertEqual(p.read_bytes(), b"a\r\nb\nc\r\n\xa5\x20\x0d")

    def test_section_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            f = RawLogFile("", "Motion_Source", directory=d, now=lambda: datetime(2026, 1, 2, 3, 4, 5))
            f.write("x")
            f.close()
            self.assertTrue((Path(d) / "Motion_Source_260102030405.txt").exists())

    def test_rotation_checked_before_write(self):
        times = iter(datetime(2026, 1, 2, 3, 4, s) for s in range(10))
        with tempfile.TemporaryDirectory() as d:
            f = RawLogFile("TSS1", directory=d, max_bytes=10, now=lambda: next(times))
            f.write_bytes(b"12345678")    # file 1: 8
            f.write_bytes(b"abcdef")      # 8 < 10 -> file 1: 14 (exceeds by one write)
            f.write_bytes(b"x")           # 14 >= 10 -> file 2
            f.close()
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()),
                             ["TSS1_260102030400.txt", "TSS1_260102030401.txt"])
            self.assertEqual((Path(d) / "TSS1_260102030400.txt").read_bytes(), b"12345678abcdef")
            self.assertEqual((Path(d) / "TSS1_260102030401.txt").read_bytes(), b"x")


if __name__ == "__main__":
    unittest.main()
