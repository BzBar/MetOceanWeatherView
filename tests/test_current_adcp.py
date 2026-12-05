"""AWAC / Continental current parsing contract (SPEC 4.2)."""
import unittest

from current_adcp import AdcpConfigError, derive_setup


class SetupTests(unittest.TestCase):
    def test_golden_setup(self):
        s = derive_setup(6.8, 2.0, 2.0, 30)
        self.assertEqual((s.interval, s.q, s.max_grid_bin, s.mid_grid_bin, s.data_grid_rows,
                          s.data_grid_interval), (2, 14, 29, 15, 15, 2))
        self.assertAlmostEqual(s.depth_offset, 8.8, delta=1e-9)

    def test_invalid_geometry(self):
        for n, bin_size in ((0, 2.0), (30, 0.0), (30, -1.0)):
            with self.assertRaises(AdcpConfigError):
                derive_setup(6.8, 2.0, bin_size, n)


from datetime import datetime  # noqa: E402

from adcp_fixtures import (CARDINALS_FRAME, CORRUPTED_FRAME, GOLDEN_FRAME, GOLDEN_TABLE,  # noqa: E402
                           REPLAY_FILE, SECOND_FRAME)
from current_adcp import (AwacFrameAssembler, ChecksumError, DataFormat, AdcpError,  # noqa: E402
                          FrameReadTimeout, NotVerifiedError, awac_layout, build_display,
                          extract_frames, history_values, make_assembler, make_parser, parse_awac)

SETUP = derive_setup(6.8, 2.0, 2.0, 30)
LAYOUT = awac_layout(30)
GOLDEN_GRID = [('11m', '0.4kts', '126°'), ('15m', '0.3kts', '143°'), ('19m', '0.4kts', '147°'),
               ('23m', '0.4kts', '148°'), ('27m', '0.4kts', '135°'), ('31m', '0.5kts', '125°'),
               ('35m', '0.3kts', '034°'), ('39m', '0.3kts', '110°'), ('43m', '0.3kts', '075°'),
               ('47m', '0.3kts', '115°'), ('51m', '0.4kts', '044°'), ('55m', '0.2kts', '093°'),
               ('59m', '0.3kts', '190°'), ('63m', '0.2kts', '121°'), ('67m', '0.7kts', '001°')]


def corrupt_checksum(frame):
    return frame[:-1] + bytes([frame[-1] ^ 0xFF])


class AwacFrameTests(unittest.TestCase):
    def test_fixture_matches_known_real_bytes(self):
        self.assertEqual(len(GOLDEN_FRAME), 390)
        self.assertEqual(GOLDEN_FRAME[118:130].hex(" "), "ab 00 68 00 63 00 7a 00 6a 00 73 00")
        self.assertEqual(GOLDEN_FRAME[-4:].hex(" "), "82 a9 7c 04")
        self.assertEqual(LAYOUT.frame_length, 390)

    def test_golden_table(self):
        r = parse_awac(GOLDEN_FRAME, SETUP, LAYOUT)
        self.assertIs(r.data_format, DataFormat.AWAC)
        self.assertEqual(r.record_time, datetime(2026, 11, 3, 21, 3, 24))
        self.assertAlmostEqual(r.temperature, 30.20, delta=1e-9)
        self.assertEqual(len(r.bins), 30)
        for b, (n, depth, _mm, _d10, kts, deg) in zip(r.bins, GOLDEN_TABLE):
            with self.subTest(bin=n):
                self.assertAlmostEqual(b.depth, depth, delta=1e-9)
                self.assertAlmostEqual(b.speed_kts, kts, delta=1e-4)
                self.assertAlmostEqual(b.dir_deg, deg, delta=1e-9)
                self.assertEqual(b.type, 0)
                self.assertEqual(b.temperature, 30.2 if n == 1 else None)

    def test_golden_display(self):
        d = build_display(parse_awac(GOLDEN_FRAME, SETUP, LAYOUT), SETUP)
        self.assertEqual(d.grid, GOLDEN_GRID)
        expected = {"deepest": (66.8, 0.7075593616, 0.8), "middle": (38.8, 0.2701943716, 109.7),
                    "surface": (10.8, 0.408207324, 125.5)}
        for level, (depth, speed, direction) in expected.items():
            rose = d.rose[level]
            self.assertAlmostEqual(rose.depth, depth, delta=1e-9)
            self.assertAlmostEqual(rose.speed, speed, delta=1e-9)
            self.assertAlmostEqual(rose.direction, direction, delta=1e-9)
            self.assertAlmostEqual(d.rose_depth[level], depth, delta=1e-9)
        self.assertEqual(len(d.profile_speed), 30)
        self.assertAlmostEqual(d.profile_dir[0][1], 125.5, delta=1e-9)
        values = history_values(d)
        self.assertEqual(len(values), 6)
        for got, want in zip(values, (0.7075593616, 0.8, 0.2701943716, 109.7, 0.408207324, 125.5)):
            self.assertAlmostEqual(got, want, delta=1e-9)

    def test_cardinals(self):
        r = parse_awac(CARDINALS_FRAME, derive_setup(1.0, 0.5, 1.0, 4), awac_layout(4))
        self.assertEqual([b.dir_deg for b in r.bins], [0.0, 90.0, 180.0, 270.0])
        self.assertAlmostEqual(r.temperature, 23.45, delta=1e-9)
        self.assertEqual(r.record_time, datetime(2026, 10, 13, 12, 30, 45))

    def test_checksum_error_code(self):
        with self.assertRaises(ChecksumError) as ctx:
            parse_awac(corrupt_checksum(GOLDEN_FRAME), SETUP, LAYOUT)
        self.assertEqual(ctx.exception.code, 5050)
        self.assertEqual(str(ctx.exception), "Checksum Error")

    def test_rejects_odd_length_wrong_id_and_length_mismatch(self):
        bad_id = bytearray(GOLDEN_FRAME)
        bad_id[1] = 0x21
        for frame in (GOLDEN_FRAME + b"\x00", bytes(bad_id), GOLDEN_FRAME[:-2],
                      GOLDEN_FRAME + b"\x00\x00"):
            with self.subTest(n=len(frame)), self.assertRaises(AdcpError):
                parse_awac(frame, SETUP, LAYOUT)
        with self.assertRaises(AdcpError):  # frame fine, configured bin count differs
            parse_awac(CARDINALS_FRAME, SETUP, LAYOUT)

    def test_invalid_bcd_date_gives_none(self):
        from adcp_fixtures import CARDINALS, build_awac_frame
        frame = build_awac_frame(CARDINALS, time_bcd=bytes.fromhex("000031022602"))  # 31 Feb
        with self.assertLogs("current_adcp", "WARNING"):
            r = parse_awac(frame, derive_setup(1.0, 0.5, 1.0, 4), awac_layout(4))
        self.assertIsNone(r.record_time)

    def test_frame_too_large(self):
        self.assertEqual(awac_layout(43).frame_length, 508)
        with self.assertRaises(AdcpConfigError):
            awac_layout(44)


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class AssemblerTests(unittest.TestCase):
    def test_drops_until_sync_and_completes_on_exact_length(self):
        a = AwacFrameAssembler(clock=Clock())
        self.assertIsNone(a.feed(b"\x00\x11" + GOLDEN_FRAME[:100]))
        self.assertEqual(a.feed(GOLDEN_FRAME[100:]), GOLDEN_FRAME)

    def test_longer_buffer_never_completes(self):
        a = AwacFrameAssembler(clock=Clock())
        with self.assertLogs("current_adcp", "WARNING") as logs:
            self.assertIsNone(a.feed(GOLDEN_FRAME + b"\xa5"))
            self.assertIsNone(a.feed(b"\x00"))
        self.assertEqual(len(logs.output), 1)
        a.reset()
        self.assertEqual(a.feed(GOLDEN_FRAME), GOLDEN_FRAME)

    def test_zero_type_or_units_never_completes(self):
        a = AwacFrameAssembler(clock=Clock())
        self.assertIsNone(a.feed(b"\xa5\x00\x00\x00"))

    def test_idle_timeout_drops_partial_frame(self):
        clock = Clock()
        a = AwacFrameAssembler(clock=clock)
        a.feed(GOLDEN_FRAME[:50])
        clock.t = 5.0
        self.assertIsNone(a.feed(b""))
        clock.t = 5.01
        with self.assertRaises(FrameReadTimeout):
            a.feed(b"")
        self.assertIsNone(a.feed(GOLDEN_FRAME[50:]))  # partial dropped; no 0xA5 -> discarded

    def test_make_assembler(self):
        a = make_assembler(DataFormat.AWAC, SETUP, clock=Clock())
        self.assertEqual(a.feed(GOLDEN_FRAME), GOLDEN_FRAME)


class FormatTests(unittest.TestCase):
    def test_workhorse_not_verified(self):
        for fmt in (DataFormat.WORKHORSE, DataFormat.WORKHORSE_PD8):
            for factory in (lambda f: make_parser(f), lambda f: make_assembler(f, SETUP),
                            lambda f: extract_frames(f, GOLDEN_FRAME, SETUP)):
                with self.subTest(fmt=fmt), self.assertRaises(NotVerifiedError):
                    factory(fmt)

    def test_make_parser_awac(self):
        self.assertEqual(make_parser(DataFormat.AWAC)(GOLDEN_FRAME, SETUP).bins[0].depth, 10.8)


class ExtractFramesTests(unittest.TestCase):
    def test_skips_lf_inserted_after_cr(self):
        data = b"\x00\xa5junk" + GOLDEN_FRAME + CORRUPTED_FRAME + SECOND_FRAME
        self.assertEqual(extract_frames(DataFormat.AWAC, data, SETUP), [GOLDEN_FRAME, SECOND_FRAME])

    def test_replay_file(self):
        frames = extract_frames(DataFormat.AWAC, REPLAY_FILE.read_bytes(), SETUP)
        self.assertEqual(frames, [GOLDEN_FRAME, SECOND_FRAME])
        r = parse_awac(frames[1], SETUP, LAYOUT)
        self.assertEqual(r.record_time, datetime(2026, 11, 4, 6, 23, 24))
        self.assertAlmostEqual(r.temperature, 30.25, delta=1e-9)
        grid = build_display(r, SETUP).grid
        self.assertEqual((grid[0], grid[14]), (('11m', '0.1kts', '027°'), ('67m', '0.6kts', '256°')))


CONT_HEADER = "  AQD    2026   11    3    8    0    1    1234"  # year m d H M S temp*100


def continental(n=3, eol="\n"):
    lines = [CONT_HEADER.ljust(47)] + ["%3d%7d%5d" % (i + 1, 100 * (i + 1), 900 * i) for i in range(n)]
    return "".join(line + eol for line in lines).encode("ascii")


class ContinentalTests(unittest.TestCase):
    SETUP3 = derive_setup(1.0, 0.0, 1.0, 3)

    def test_parse(self):
        for eol in ("\n", "\r\n"):
            r = make_parser(DataFormat.CONTINENTAL)(continental(eol=eol), self.SETUP3)
            self.assertIs(r.data_format, DataFormat.CONTINENTAL)
            self.assertEqual(r.record_time, datetime(2026, 11, 3, 8, 0, 1))
            self.assertAlmostEqual(r.temperature, 12.34, delta=1e-9)
            self.assertEqual([b.depth for b in r.bins], [2.0, 3.0, 4.0])
            self.assertEqual([b.dir_deg for b in r.bins], [0.0, 90.0, 180.0])
            self.assertAlmostEqual(r.bins[1].speed_kts, 200 * 0.0019438444, delta=1e-12)
            self.assertEqual([b.temperature for b in r.bins], [12.34, None, None])

    def test_assembler_completes_on_line_count(self):
        a = make_assembler(DataFormat.CONTINENTAL, self.SETUP3, clock=Clock())
        data = continental()
        self.assertIsNone(a.feed(data[:-1]))
        self.assertEqual(a.feed(data[-1:]), data)

    def test_extract_frames(self):
        data = continental() * 2
        self.assertEqual(extract_frames(DataFormat.CONTINENTAL, data, self.SETUP3), [continental()] * 2)
