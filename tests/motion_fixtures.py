"""Synthetic TSS1 capture built from SPEC 4.4.2-4.4.4 (no real capture available).

First 40 lines (the 4.4.4 golden set, replayed with 100 ms spacing from T0):
  line 0      partial `3D21  0000U 0141 -0041` (rejected)
  lines 1-39  39 valid records, heave 0000 on all; status U on all
              roll  0141 on valid #0-6 (7 lines), 0142 on #7-38 (32 lines) -> avg 55.31/39 = 1.4182
              pitch -0041 everywhere except valid #20 = -0040 (38 + 1)  -> avg -15.98/39 = -0.4097
              valid #0 is the 4.4.3 golden `:013D0F  0000U 0141 -0041` (acceptance S3 first record)
Then the six real example lines of 4.4.2 (incl. golden `:0A3C82 -0010U-2522  1875`) and the
real glued pair (lost CRLF, rejected). Every line ends in CRLF.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path

PARTIAL_LINE = "3D21  0000U 0141 -0041"
GOLDEN_LINE_1 = ":013D0F  0000U 0141 -0041"
GOLDEN_LINE_2 = ":0A3C82 -0010U-2522  1875"
REAL_EXAMPLES = [GOLDEN_LINE_1, ":053D31 -0001U 0279  0205", GOLDEN_LINE_2,
                 ":023CA2 -0010U 1001  3656", ":053C4B -0017U 0078 -0195",
                 ":133BE8  0009U 0401  0581"]
GLUED_PAIR = ":003D0F  0000U 0112 -00552013D1C  0000U 0115 -0051"


def _tss1(counter, heave, roll, pitch, status="U"):
    return f":{counter:02X}3D0F {heave: 05d}{status}{roll: 05d} {pitch: 05d}"


GOLDEN_VALID = [_tss1(1 + k, 0, 141 if k < 7 else 142, -40 if k == 20 else -41) for k in range(39)]
GOLDEN_40 = [PARTIAL_LINE] + GOLDEN_VALID
CAPTURE_LINES = GOLDEN_40 + REAL_EXAMPLES + [GLUED_PAIR]
CAPTURE_BYTES = "".join(line + "\r\n" for line in CAPTURE_LINES).encode("ascii")
CAPTURE_PATH = Path(__file__).resolve().parent.parent / "captures" / "sensor_TTS_DMS-25.bin"

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def golden_times():
    """Synthetic 100 ms spacing for the 40 golden lines."""
    return [T0 + timedelta(milliseconds=100 * i) for i in range(40)]


if __name__ == "__main__":  # regenerate the capture file
    CAPTURE_PATH.write_bytes(CAPTURE_BYTES)
