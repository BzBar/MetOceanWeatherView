"""Reader threads: FILE/PORT acquisition per domain (SPEC 2.3, 2.5, 3.1, 3.3, 5.4)."""
import json
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from functools import partial
from pathlib import Path
from unittest import mock

from adcp_fixtures import CORRUPTED_FRAME, GOLDEN_FRAME, SECOND_FRAME
from config import FileSettings, SensorConfig, SerialSettings
from current_adcp import AwacFrameAssembler, NotVerifiedError, derive_setup, make_parser
from current_factory import _SUPPORTED, create_current_reader
from current_reader import CurrentSourceReader, ListFrameSource, SerialFrameSource
from file_reader import FileReader
from message_logger import MessageLogger
from motion_fixtures import CAPTURE_BYTES
from raw_log_file import RawLogFile
from motion_reader import FORMATS, MotionSourceReader
from reader_factory import create_input_reader
from serial_reader import SerialReader
from shared_model import SharedInputModel
from wave_tide import K
from wave_tide_reader import WaveTideSourceReader
from weather_snapshot import WeatherSnapshot

ROOT = Path(__file__).resolve().parents[1]
SVF = ROOT / "data" / "MidasDWR_261102102133_SVF.txt"
SETUP = derive_setup(6.8, 2.0, 2.0, 30)


def wait_until(pred, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.005)
    return pred()


class FakePort:
    """Stand-in for serial.Serial: serves chunks, then empty reads (timeouts)."""

    def __init__(self, chunks=()):
        self.chunks = list(chunks)
        self.closed = False
        self.terminators = []

    def _next(self):
        if self.chunks:
            return self.chunks.pop(0)
        time.sleep(0.005)
        return b""

    def read_until(self, expected=b"\n", size=None):
        self.terminators.append(expected)
        return self._next()

    def read(self, size=1):
        return self._next()

    @property
    def in_waiting(self):
        return 0

    def close(self):
        self.closed = True


def serial_settings(**kw):
    return SerialSettings(**{"port": "COM9", "baud_rate": 9600, "parity": "N", "data_bits": 8,
                             "stop_bits": 1.0, "timeout_ms": 50, **kw})


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.model = SharedInputModel()
        self.logger = MessageLogger(self.tmp / "capture")
        self.readers = []

    def tearDown(self):
        for reader in self.readers:
            reader.stop()

    def run_reader(self, reader):
        self.readers.append(reader)
        reader.start()
        return reader

    def events(self):
        path = self.tmp / "capture" / "raw-messages.ndjson"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def write(self, name, data):
        path = self.tmp / name
        path.write_bytes(data) if isinstance(data, bytes) else path.write_text(data)
        return path


class WeatherReaderTests(Base):
    def test_file_reader_replays_lines_loops_and_logs(self):
        path = self.write("met.txt", "﻿line one\r\n\r\nline two\n")
        got = []
        reader = self.run_reader(FileReader(FileSettings(path, 1.0, True), self.model, self.logger, got.append))
        self.assertTrue(wait_until(lambda: len(got) >= 4))
        self.assertEqual(got[:4], ["line one", "line two", "line one", "line two"])
        self.assertEqual(reader._thread.name, "metrtgen2-input-reader")
        self.assertTrue(reader._thread.daemon)
        self.assertEqual(self.model.snapshot().connection_status, "connected")
        self.assertIn(self.model.raw_message, ("line one", "line two"))
        raw = [e for e in self.events() if e["event_type"] == "raw_message"]
        self.assertEqual(raw[0]["raw_message"], "line one")
        reader.stop()
        self.assertFalse(reader._thread.is_alive())
        self.assertEqual(self.model.snapshot().connection_status, "stopped")

    def test_file_reader_without_loop_stops_at_eof(self):
        path = self.write("met.txt", "a\nb\n")
        got = []
        reader = self.run_reader(FileReader(FileSettings(path, 1.0, False), self.model, self.logger, got.append))
        self.assertTrue(wait_until(lambda: not reader._thread.is_alive()))
        self.assertEqual(got, ["a", "b"])

    def test_missing_file_sets_error_and_ends_without_retry(self):
        reader = self.run_reader(FileReader(FileSettings(self.tmp / "gone.txt", 1.0, True), self.model,
                                            self.logger, lambda raw: None))
        self.assertTrue(wait_until(lambda: not reader._thread.is_alive()))
        snap = self.model.snapshot()
        self.assertEqual(snap.connection_status, "error")
        self.assertIn("gone.txt", snap.last_error)
        self.assertEqual([e["state"] for e in self.events() if e["event_type"] == "transport"][-1], "error")

    def test_serial_reader_keeps_terminator_and_ignores_empty_reads(self):
        port = FakePort([b"r1 a\r\n", b"", b"r2 \xff\r\n"])
        got = []
        with mock.patch("serial.serial_for_url", return_value=port) as opener:
            reader = self.run_reader(SerialReader(serial_settings(line_terminator="\r\n"), self.model,
                                                  self.logger, got.append))
            self.assertTrue(wait_until(lambda: len(got) == 2))
        self.assertEqual(got, ["r1 a\r\n", "r2 �\r\n"])
        self.assertEqual(port.terminators[0], b"\r\n")
        self.assertEqual(opener.call_args.kwargs["baudrate"], 9600)
        self.assertEqual(opener.call_args.kwargs["timeout"], 0.05)
        self.assertEqual(self.model.snapshot().connection_status, "connected")
        reader.stop()
        self.assertTrue(port.closed)

    def test_serial_open_failure_sets_error_no_retry(self):
        reader = self.run_reader(SerialReader(serial_settings(port="/nonexistent/tty.metrtgen2"), self.model,
                                              self.logger, lambda raw: None))
        self.assertTrue(wait_until(lambda: not reader._thread.is_alive()))
        self.assertEqual(self.model.snapshot().connection_status, "error")

    def test_factory_chooses_by_transport(self):
        path = self.write("met.txt", "x\n")
        file_settings = mock.Mock(file=FileSettings(path, 1.0, True), serial=None)
        port_settings = mock.Mock(file=None, serial=serial_settings())
        self.assertIsInstance(create_input_reader(file_settings, self.model, self.logger, print), FileReader)
        self.assertIsInstance(create_input_reader(port_settings, self.model, self.logger, print), SerialReader)


def wave_sensor(path=SVF, delay=1.0, fmt="MidasDWR", section="TideWave_Source", serial=None, log_raw=False):
    file = FileSettings(path, delay, True) if path else None
    return SensorConfig(section, file=file, serial=serial, data_format=fmt, log_raw=log_raw)


class WaveTideReaderTests(Base):
    def test_file_replay_publishes_records_and_raw_messages(self):
        reader = self.run_reader(WaveTideSourceReader(wave_sensor(), self.model, self.logger, 0.0))
        self.assertTrue(wait_until(lambda: len(self.model.snapshot().wave_tide.wave_history) >= 2))
        wt = self.model.snapshot().wave_tide
        self.assertEqual(wt.status, "connected")
        self.assertAlmostEqual(wt.wave_history[0].value("WaterLevel"), 16.851090094574413, delta=1e-9)
        self.assertEqual(reader._thread.name, "metrtgen2-TideWave_Source-file-reader")
        self.assertTrue(reader._thread.daemon)
        self.assertIsNotNone(self.model.raw_message)  # F1: wave/tide overwrites latest_raw_message
        self.assertTrue(any(e.get("raw_message", "").startswith("T\tp=16.897") for e in self.events()))
        reader.stop()
        self.assertEqual(self.model.snapshot().wave_tide.status, "stopped")

    def test_midas_file_paced_once_per_prompt(self):
        self.run_reader(WaveTideSourceReader(wave_sensor(delay=400), self.model, self.logger, 0.0))
        # Line 2 is the first `>`: the tide A record is out, then the reader waits 400 ms.
        self.assertTrue(wait_until(lambda: self.model.snapshot().wave_tide.latest_tide is not None))
        self.assertEqual(self.model.raw_message, ">")
        time.sleep(0.15)
        self.assertEqual(self.model.raw_message, ">")
        # Second `>` emits wave A; lines 3-8 between prompts are not paced.
        self.assertTrue(wait_until(lambda: self.model.snapshot().wave_tide.latest_wave is not None, 1.0))

    def test_other_format_paced_per_line(self):
        path = self.write("730d.txt", "T\tp=1.0\nW\tHs=1.0\tT1=4\n")
        self.run_reader(WaveTideSourceReader(wave_sensor(path, 300, "730D"), self.model, self.logger, 0.0))
        self.assertTrue(wait_until(lambda: self.model.snapshot().wave_tide.latest_tide is not None))
        time.sleep(0.1)
        self.assertIsNone(self.model.snapshot().wave_tide.latest_wave)
        self.assertTrue(wait_until(lambda: self.model.snapshot().wave_tide.latest_wave is not None, 1.0))

    def test_baro_from_fresh_weather_only(self):
        reader = WaveTideSourceReader(wave_sensor(), self.model, self.logger, 0.0)
        self.assertEqual(reader._baro_pressure_dbar(), 0.0)
        weather = WeatherSnapshot(datetime(2020, 1, 1), 1, *[None] * 8, 1010.0, None, "raw")
        self.model.publish_weather(weather)
        self.assertAlmostEqual(reader._baro_pressure_dbar(), 10.1, delta=1e-12)
        self.model._last_weather_update_utc = datetime.now(timezone.utc) - timedelta(seconds=7201)
        self.assertEqual(reader._baro_pressure_dbar(), 0.0)

    def test_baro_and_wlc_applied_to_records(self):
        self.model.publish_weather(WeatherSnapshot(datetime(2020, 1, 1), 1, *[None] * 8, 1010.0, None, "raw"))
        self.run_reader(WaveTideSourceReader(wave_sensor(), self.model, self.logger, 0.25))
        self.assertTrue(wait_until(lambda: self.model.snapshot().wave_tide.latest_wave is not None))
        wave = self.model.snapshot().wave_tide.wave_history[0]
        self.assertAlmostEqual(wave.value("WaterLevel"), (16.926920 - 10.1) * K + 0.25, delta=1e-9)

    def test_construction_errors_raise(self):
        with self.assertRaises(ValueError):
            WaveTideSourceReader(wave_sensor(fmt="SBE26PLUS"), self.model, self.logger, 0.0)
        with self.assertRaises(ValueError):
            WaveTideSourceReader(wave_sensor(path=None), self.model, self.logger, 0.0)

    def test_port_lines_and_raw_log(self):
        lines = SVF.read_bytes().splitlines(keepends=True)
        port = FakePort(lines)
        with mock.patch("serial.serial_for_url", return_value=port), \
                mock.patch("wave_tide_reader.RawLogFile", partial(RawLogFile, directory=self.tmp / "RawData")):
            reader = self.run_reader(WaveTideSourceReader(
                wave_sensor(path=None, serial=serial_settings(), log_raw=True), self.model, self.logger, 0.0))
            self.assertTrue(wait_until(lambda: len(self.model.snapshot().wave_tide.wave_history) == 2))
        self.assertEqual(len(self.model.snapshot().wave_tide.tide_history), 2)
        self.assertEqual(self.model.raw_message, ">\r\n")  # PORT keeps the terminator
        reader.stop()
        self.assertTrue(port.closed)
        (raw_file,) = (self.tmp / "RawData").glob("MidasDWR_*.txt")
        self.assertEqual(raw_file.read_bytes(), SVF.read_bytes())

    def test_reader_exception_sets_error(self):
        reader = self.run_reader(WaveTideSourceReader(wave_sensor(path=self.tmp / "gone.txt"), self.model,
                                                      self.logger, 0.0))
        self.assertTrue(wait_until(lambda: not reader._thread.is_alive()))
        self.assertEqual(self.model.snapshot().wave_tide.status, "error")


class CurrentReaderTests(Base):
    def current(self, frames, delay=0.001, loop=True):
        return CurrentSourceReader(ListFrameSource(frames, delay, loop), make_parser(_SUPPORTED["AWAC"]), SETUP,
                                   self.model, self.logger)

    def test_list_source_publishes_and_loops(self):
        reader = self.run_reader(self.current([GOLDEN_FRAME, SECOND_FRAME]))
        self.assertTrue(wait_until(lambda: len(self.model.snapshot().current.history) >= 3))
        cur = self.model.snapshot().current
        self.assertEqual(cur.status, "connected")
        self.assertEqual(reader._thread.name, "metrtgen2-current-reader")
        self.assertTrue(reader._thread.daemon)
        self.assertEqual(cur.latest.received_at.tzinfo, timezone.utc)
        self.assertEqual(cur.latest.record.received_at, cur.latest.received_at)

    def test_list_source_waits_before_each_frame_and_stops_without_loop(self):
        reader = self.run_reader(self.current([GOLDEN_FRAME], delay=0.3, loop=False))
        time.sleep(0.1)
        self.assertIsNone(self.model.snapshot().current.latest)
        self.assertTrue(wait_until(lambda: not reader._thread.is_alive(), 1.0))
        cur = self.model.snapshot().current
        self.assertEqual(cur.latest.display.grid[0], ("11m", "0.4kts", "126°"))
        self.assertEqual(cur.status, "stopped")

    def test_frame_error_is_not_fatal(self):
        reader = self.run_reader(self.current([CORRUPTED_FRAME, GOLDEN_FRAME], loop=False))
        self.assertTrue(wait_until(lambda: not reader._thread.is_alive()))
        cur = self.model.snapshot().current
        self.assertIsNotNone(cur.latest)
        self.assertEqual(len(cur.history), 1)

    def test_frame_error_keeps_connected_with_detail(self):
        reader = self.run_reader(self.current([GOLDEN_FRAME[:-2] + b"\x00\x00"]))
        self.assertTrue(wait_until(lambda: self.model.snapshot().current.error is not None))
        self.assertEqual(self.model.snapshot().current.error, "Checksum Error")
        reader.stop()

    def test_unexpected_error_ends_thread(self):
        def boom(frame, setup):
            raise NotVerifiedError("Current DataFormat WORKHORSE is not verified")
        reader = self.run_reader(CurrentSourceReader(ListFrameSource([GOLDEN_FRAME], 0.001, True), boom, SETUP,
                                                     self.model, self.logger))
        self.assertTrue(wait_until(lambda: not reader._thread.is_alive()))
        self.assertEqual(self.model.snapshot().current.status, "error")

    def test_serial_source_assembles_frames_and_logs_raw_chunks(self):
        port = FakePort([GOLDEN_FRAME[:100], GOLDEN_FRAME[100:]])
        written = []
        raw_log = mock.Mock(write_bytes=written.append)
        source = SerialFrameSource(serial_settings(), AwacFrameAssembler(timeout=0.05), raw_log)
        with mock.patch("serial.serial_for_url", return_value=port) as opener:
            reader = self.run_reader(CurrentSourceReader(source, make_parser(_SUPPORTED["AWAC"]), SETUP,
                                                         self.model, self.logger))
            self.assertTrue(wait_until(lambda: self.model.snapshot().current.latest is not None))
            # idle > timeout: FrameReadTimeout keeps `connected` with detail, one transport event per streak
            self.assertTrue(wait_until(lambda: self.model.snapshot().current.error is not None))
            time.sleep(0.15)
        self.assertEqual(opener.call_args.kwargs["timeout"], 0.25)
        self.assertEqual(b"".join(written), GOLDEN_FRAME)
        self.assertEqual(self.model.snapshot().current.status, "connected")
        timeouts = [e for e in self.events() if e.get("state") == "timeout"]
        self.assertEqual(len(timeouts), 1)
        reader.stop()
        self.assertTrue(port.closed)

    def test_factory(self):
        path = self.write("awac.bin", GOLDEN_FRAME + CORRUPTED_FRAME + SECOND_FRAME)
        settings = mock.Mock(adcp=mock.Mock(head_depth=6.8, blanking=2.0, bin_size=2.0, number_of_bins=30))
        sensor = SensorConfig("Current_Source", file=FileSettings(path, 1.0, True), data_format="AWAC")
        reader = create_current_reader(sensor, settings, self.model, self.logger)
        self.assertEqual(reader._source._frames, [GOLDEN_FRAME, SECOND_FRAME])
        self.assertEqual(reader._source._delay, 0.001)
        with self.assertRaises(NotVerifiedError):
            create_current_reader(SensorConfig("Current_Source", file=sensor.file, data_format="WORKHORSE"),
                                  settings, self.model, self.logger)
        with self.assertRaises(ValueError):
            create_current_reader(SensorConfig("Current_Source", file=sensor.file, data_format="FOO"),
                                  settings, self.model, self.logger)


def motion_sensor(path, delay=1.0, fmt="TSS1", serial=None, log_raw=False):
    file = FileSettings(path, delay, False) if path else None
    return SensorConfig("Motion_Source", file=file, serial=serial, data_format=fmt, log_raw=log_raw)


class MotionReaderTests(Base):
    def test_file_replay_publishes_and_rejects(self):
        path = self.write("tss1.bin", CAPTURE_BYTES + b":013D0F  00")  # unterminated tail
        reader = self.run_reader(MotionSourceReader(motion_sensor(path), self.model, self.logger))
        self.assertTrue(wait_until(lambda: not reader._thread.is_alive()))
        m = self.model.snapshot().motion
        self.assertEqual(reader._thread.name, "metrtgen2-motion-reader")
        self.assertTrue(reader._thread.daemon)
        self.assertEqual(m.valid_count, 45)
        self.assertEqual(m.rejected_count, 3)  # partial first line, glued pair, end-of-pass remainder
        self.assertEqual(m.status, "stopped")

    def test_file_delay_per_frame(self):
        path = self.write("tss1.bin", CAPTURE_BYTES)
        self.run_reader(MotionSourceReader(motion_sensor(path, delay=300), self.model, self.logger))
        self.assertTrue(wait_until(lambda: self.model.snapshot().motion.rejected_count == 1))
        time.sleep(0.1)
        self.assertEqual(self.model.snapshot().motion.valid_count, 0)
        self.assertTrue(wait_until(lambda: self.model.snapshot().motion.valid_count == 1, 1.0))

    def test_port_records_and_timeout_status(self):
        port = FakePort([b":013D0F  0000U 0141 -0041\r\n"])
        with mock.patch("serial.serial_for_url", return_value=port) as opener:
            self.run_reader(MotionSourceReader(motion_sensor(None, serial=serial_settings(timeout_ms=2000)),
                                               self.model, self.logger))
            self.assertTrue(wait_until(lambda: self.model.snapshot().motion.status == "timeout"))
        m = self.model.snapshot().motion
        self.assertEqual(m.valid_count, 1)
        self.assertEqual(m.error, "Timeout after 2 seconds")
        self.assertEqual(port.terminators[0], b"\r\n")
        self.assertEqual(opener.call_args.kwargs["timeout"], 2.0)

    def test_formats_and_construction_errors(self):
        self.assertEqual(sorted(FORMATS), ["TSS1"])
        with self.assertRaises(ValueError):
            MotionSourceReader(motion_sensor(self.tmp / "x", fmt="TSS3"), self.model, self.logger)
        with self.assertRaises(ValueError):
            MotionSourceReader(motion_sensor(None), self.model, self.logger)


class DegenerateReplayTests(Base):
    """Loop=1 passes that never reach a pacing wait still wait once per pass (no busy loop)."""

    def assertBounded(self, module, reader):
        with mock.patch(f"{module}.open", wraps=open, create=True) as opened:
            self.run_reader(reader)
            time.sleep(0.3)
            t0 = time.monotonic()
            reader.stop()
        self.assertLess(time.monotonic() - t0, 0.2)
        self.assertFalse(reader._thread.is_alive())
        self.assertLessEqual(opened.call_count, 5)  # 100 ms per pass over 0.3 s

    def test_weather_empty_file(self):
        path = self.write("met.txt", "")
        self.assertBounded("file_reader", FileReader(FileSettings(path, 100, True), self.model, self.logger, print))

    def test_wave_tide_empty_file_and_no_prompt(self):
        for name, text in (("empty.txt", ""), ("noprompt.txt", "T\tp=16.897\n")):
            with self.subTest(name):
                sensor = wave_sensor(self.write(name, text), 100)
                self.assertBounded("wave_tide_reader", WaveTideSourceReader(sensor, self.model, self.logger, 0.0))

    def test_motion_empty_file_and_no_crlf(self):
        for name, data in (("empty.bin", b""), ("nocrlf.bin", b":013D0F  0000U 0141 -0041")):
            with self.subTest(name):
                sensor = SensorConfig("Motion_Source", file=FileSettings(self.write(name, data), 100, True),
                                      data_format="TSS1")
                self.assertBounded("motion_reader", MotionSourceReader(sensor, self.model, self.logger))
        self.assertLessEqual(self.model.snapshot().motion.rejected_count, 5)


if __name__ == "__main__":
    unittest.main()
