"""Model -> dict adapter for the Motion page and /api/state.motion (SPEC 6.A MV, 6.B 4.5)."""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone

from motion import CAP437_WINDOW_SIZE


def _summary(summary):
    if summary is None:
        return None
    d = asdict(summary)
    d["record_time"] = summary.record_time.isoformat()
    return d


def motion_view(state, freshness_seconds=60.0, now=None, limits=None):
    """limits: OperationalLimits or None; a missing Pitch/Roll/HeaveLimit ignores that axis."""
    if state is None:
        return None
    now = now or datetime.now(timezone.utc)
    updated = state.last_update_utc
    age = None if updated is None else max(0.0, (now - updated).total_seconds())
    latest = state.latest
    cap = state.cap437
    lim = (limits.limits if limits else {}).get
    exceed = None if cap is None else cap.last_exceed(lim("PitchLimit"), lim("RollLimit"), lim("HeaveLimit"))
    return {
        "status": state.status,
        "error": state.error,
        "source_format": latest.source_format if latest else None,
        "age_seconds": age,
        "stale": age is None or age > freshness_seconds,
        "freshness_threshold_seconds": freshness_seconds,
        "last_update_time": updated.strftime("%H:%M:%S UTC") if updated else None,
        "latest": None if latest is None else {
            "heave": latest.heave, "pitch": latest.pitch, "roll": latest.roll,
            "sensor_settled": latest.settled, "received_at": latest.received_at.isoformat()},
        "logging_enabled": None,  # Not wired until delivery exists (Motion-04 is formatter only)
        "cap437": None if cap is None else {
            "text": cap.text, "entries": cap.entries, "minutes": cap.minutes,
            "roll_min": cap.roll_min, "roll_max": cap.roll_max, "pitch_max": cap.pitch_max,
            "pitch_min": cap.pitch_min, "max_heave": cap.max_heave,
            "last_exceed_utc": None if exceed is None else exceed.isoformat(),
            "window_seconds": CAP437_WINDOW_SIZE},
        "counts": {"valid": state.valid_count, "rejected": state.rejected_count,
                   "unsettled": state.unsettled_count},
        "statistics": {"window": _summary(state.current_window),
                       "last_minute": _summary(state.last_minute_summary)},
        "history": [{"time": p.received_at.replace(microsecond=0).isoformat(),
                     "heave": p.heave, "pitch": p.pitch, "roll": p.roll}
                    for p in state.dashboard_history],
    }
