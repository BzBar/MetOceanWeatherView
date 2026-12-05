"""Synthetic AWAC 0x20 frames built from SPEC 4.2.4 golden values (no real capture available)."""
import struct
from pathlib import Path

# Golden header bytes 0..29 (frame at offset 16,045 of the real capture).
GOLDEN_HEADER = bytes.fromhex(
    "a520c300032403212611000000009800643c7000f5fffeff00317220cc0b")
GOLDEN_TIME_BCD = GOLDEN_HEADER[4:10]  # 2026-11-03 21:03:24
TIME_BCD = bytes.fromhex("304513122610")  # 2026-10-13 12:30:45
SECOND_TIME_BCD = bytes.fromhex("232404062611")  # 2026-11-04 06:23:24
CARDINALS = [(0, 100, 5), (100, 0, 5), (0, -100, 5), (-100, 0, 5)]  # (beam1, beam2, amplitude)
SEED = 0xB58C

# (beam1, beam2) per bin, chosen so round(hypot) and round(10*bearing) reproduce the
# 30-row golden table exactly (nearest integers to s*sin(dir), s*cos(dir) that match).
# beam1[0..5] equal the real cells-start bytes ab 68 63 7a 6a 73.
GOLDEN_CELLS = [
    (171, -122), (104, -91), (99, -132), (122, -95), (106, -163), (115, -152), (110, -175),
    (100, -117), (129, -127), (152, -86), (196, -135), (103, -212), (83, 124), (65, -69),
    (131, -47), (138, -44), (137, 36), (124, -72), (128, -59), (3, 119), (131, 136),
    (93, 138), (94, -5), (29, -103), (-30, -166), (15, 2), (99, -59), (-16, 52), (5, 364),
    (-89, 94)]

# Golden table: bin, depth, speed mm/s, dir10, kts, deg.
GOLDEN_TABLE = [
    (1, 10.8, 210, 1255, 0.4082, 125.5), (2, 12.8, 138, 1312, 0.2683, 131.2),
    (3, 14.8, 165, 1431, 0.3207, 143.1), (4, 16.8, 155, 1279, 0.3013, 127.9),
    (5, 18.8, 194, 1470, 0.3771, 147.0), (6, 20.8, 191, 1429, 0.3713, 142.9),
    (7, 22.8, 207, 1478, 0.4024, 147.8), (8, 24.8, 154, 1395, 0.2994, 139.5),
    (9, 26.8, 181, 1346, 0.3518, 134.6), (10, 28.8, 175, 1195, 0.3402, 119.5),
    (11, 30.8, 238, 1246, 0.4626, 124.6), (12, 32.8, 236, 1541, 0.4587, 154.1),
    (13, 34.8, 149, 338, 0.2896, 33.8), (14, 36.8, 95, 1367, 0.1847, 136.7),
    (15, 38.8, 139, 1097, 0.2702, 109.7), (16, 40.8, 145, 1077, 0.2819, 107.7),
    (17, 42.8, 142, 753, 0.2760, 75.3), (18, 44.8, 143, 1201, 0.2780, 120.1),
    (19, 46.8, 141, 1147, 0.2741, 114.7), (20, 48.8, 119, 14, 0.2313, 1.4),
    (21, 50.8, 189, 439, 0.3674, 43.9), (22, 52.8, 166, 340, 0.3227, 34.0),
    (23, 54.8, 94, 930, 0.1827, 93.0), (24, 56.8, 107, 1643, 0.2080, 164.3),
    (25, 58.8, 169, 1902, 0.3285, 190.2), (26, 60.8, 15, 824, 0.0292, 82.4),
    (27, 62.8, 115, 1208, 0.2235, 120.8), (28, 64.8, 54, 3429, 0.1050, 342.9),
    (29, 66.8, 364, 8, 0.7076, 0.8), (30, 68.8, 129, 3166, 0.2508, 316.6)]


def checksum(body: bytes) -> int:
    return (SEED + sum(struct.unpack(f"<{len(body) // 2}H", body))) & 0xFFFF


def build_awac_frame(cells, time_bcd=TIME_BCD, temp_raw=2345, beam3=None, amps=None,
                     gap=bytes(88)) -> bytes:
    """cells = [(beam1, beam2[, amplitude]), ...]; frame length per SPEC 4.2.3."""
    n = len(cells)
    length = 118 + 9 * n + 2
    length += length % 2
    header = bytearray(GOLDEN_HEADER)
    header[2:4] = struct.pack("<H", length // 2)
    header[4:10] = time_bcd
    header[28:30] = struct.pack("<h", temp_raw)
    if amps is None:
        amps = bytes(c[2] if len(c) > 2 else 0x82 for c in cells) * 3
    body = (bytes(header) + gap + struct.pack(f"<{n}h", *(c[0] for c in cells))
            + struct.pack(f"<{n}h", *(c[1] for c in cells))
            + struct.pack(f"<{n}h", *(beam3 or [0] * n)) + amps)
    body += bytes(length - 2 - len(body))  # odd-N fill byte (INFERRED)
    return body + struct.pack("<H", checksum(body))


def _golden_frame() -> bytes:
    # beam3[2] high byte = 0x0D at offset 0xF3, like the real capture's CR byte.
    beam3 = [0] * 30
    beam3[2] = 0x0D00
    amps = bytes([0x82] * 89 + [0xA9])  # last amplitude bytes 82 a9 as in the real frame
    frame = build_awac_frame(GOLDEN_CELLS, GOLDEN_TIME_BCD, 3020, beam3, amps)
    # Undecoded gap word at byte 30 tuned so the checksum equals the real 0x047C.
    gap = struct.pack("<H", (0x047C - checksum(frame[:-2])) & 0xFFFF) + bytes(86)
    return build_awac_frame(GOLDEN_CELLS, GOLDEN_TIME_BCD, 3020, beam3, amps, gap)


GOLDEN_FRAME = _golden_frame()
CR_OFFSET = 0xF3
# Capture-tool defect: stray 0x0A inserted after the 0x0D data byte.
CORRUPTED_FRAME = GOLDEN_FRAME[:CR_OFFSET + 1] + b"\x0a" + GOLDEN_FRAME[CR_OFFSET + 1:]
SECOND_CELLS = [(20, 40)] + GOLDEN_CELLS[1:28] + [(-301, -75)] + GOLDEN_CELLS[29:]
SECOND_FRAME = build_awac_frame(SECOND_CELLS, SECOND_TIME_BCD, 3025)
CARDINALS_FRAME = build_awac_frame(CARDINALS)
REPLAY_FILE = Path(__file__).resolve().parents[1] / "data" / "AWAC_BELQ_bin_can_run.txt"


def write_replay_file(path=REPLAY_FILE) -> None:
    """valid frame, corrupted copy, second valid frame (FILE replay fixture)."""
    Path(path).write_bytes(GOLDEN_FRAME + CORRUPTED_FRAME + SECOND_FRAME)


if __name__ == "__main__":
    write_replay_file()
