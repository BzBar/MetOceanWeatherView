"""Motion one-minute datagram (SPEC 4.4.5, 8.3.5); formatter only, no caller."""
from __future__ import annotations

STAMP = "%Y-%m-%d %H:%M:%S"


def _fmt(fmt, value, present) -> str:
    return fmt % value if present and value is not None else "NULL"


def format_motion_datagram(summary) -> str:
    s = summary
    heave = s.count > 0 and s.heave_count > 0
    return ",".join([s.record_time.strftime(STAMP)]
                    + [_fmt("%.2f", v, heave) for v in (s.heave_avg, s.heave_min, s.heave_max)]
                    + [_fmt("%.1f", v, s.count > 0) for v in (s.pitch_avg, s.pitch_min, s.pitch_max,
                                                               s.roll_avg, s.roll_min, s.roll_max)])
