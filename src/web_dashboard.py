"""Stdlib-only read-only web dashboard: one HTML page plus /api/state (SPEC 6.B)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Optional

from motion_view import motion_view
from shared_model import SharedInputModel
from wave_tide import (CURRENT_PARAMETER_DEFINITIONS, TIDE_PARAMETER_DEFINITIONS,
                       WAVE_PARAMETER_DEFINITIONS, WaveTideRecord, derive_current_vector,
                       display_unit)

DEFAULT_FRESHNESS_SECONDS = 60.0

# Placeholder page; T12-T14 replace it with the full single-file dashboard.
WEB_DASHBOARD_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MetRTGen2 | Meteorology</title>
</head>
<body>
<header><div class="eyebrow">METRTGEN2 / LOCAL READ-ONLY VIEW</div><h1>Meteorology</h1></header>
<main id="meteorology" class="page"><div id="notice" class="message">Waiting for SharedInputModel...</div></main>
</body>
</html>
"""

_WEATHER_KEYS = ("wind_speed_1", "wind_direction_1", "wind_gust_1", "wind_speed_2",
                 "wind_direction_2", "wind_gust_2", "temperature", "humidity", "pressure", "rainfall")


def _utc(ts: datetime) -> datetime:
    # Naive timestamps are assumed UTC.
    return ts.replace(tzinfo=timezone.utc) if ts.tzinfo is None else ts.astimezone(timezone.utc)


def _age_seconds(ts: Optional[datetime], now: Optional[datetime] = None) -> Optional[float]:
    if ts is None:
        return None
    now = now or datetime.now(timezone.utc)
    return max(0.0, (_utc(now) - _utc(ts)).total_seconds())


def _time_utc(ts: Optional[datetime]) -> Optional[str]:
    return None if ts is None else _utc(ts).strftime("%H:%M:%S UTC")


def _wave_tide_record_payload(record: Optional[WaveTideRecord]) -> Optional[dict]:
    if record is None:
        return None
    return {
        "kind": record.kind,
        "source_format": record.source_format,
        "received_at": _utc(record.received_at).isoformat(),
        "fields": [{"name": f.name, "value": f.value, "unit": f.unit,
                    "display_unit": display_unit(record, f.name)} for f in record.fields],
        "current_vector": derive_current_vector(record),
    }


def _rose_value(value) -> Optional[dict]:
    return None if value is None else {"depth": value.depth, "speed": value.speed,
                                       "direction": value.direction}


def _current_payload(current) -> Optional[dict]:
    if current is None:
        return None
    sample = current.latest
    latest = None
    if sample is not None:
        record, display = sample.record, sample.display
        latest = {
            "data_format": record.data_format.value,
            "received_at": _utc(sample.received_at).isoformat(),
            "record_time": (record.record_time.strftime("%H:%M:%S %d-%b-%Y")
                            if record.record_time else None),
            "temperature": record.temperature,
            "bins": [{"depth": b.depth, "speed_kts": b.speed_kts, "dir_deg": b.dir_deg}
                     for b in record.bins],
            "rose": {level: _rose_value(display.rose.get(level))
                     for level in ("deepest", "middle", "surface")},
            "grid": [list(row) for row in display.grid],
        }
    return {
        "status": current.status,
        "error": current.error,
        "age_seconds": _age_seconds(current.last_update_utc),
        "last_update_time": _time_utc(current.last_update_utc),
        "history": [list(row) for row in current.history],
        "latest": latest,
    }


def _wave_tide_payload(wt) -> Optional[dict]:
    if wt is None:
        return None
    return {
        "status": wt.status,
        "error": wt.error,
        "age_seconds": _age_seconds(wt.last_update_utc),
        "last_update_time": _time_utc(wt.last_update_utc),
        "latest_wave": _wave_tide_record_payload(wt.latest_wave),
        "latest_tide": _wave_tide_record_payload(wt.latest_tide),
        "wave_history": [_wave_tide_record_payload(r) for r in wt.wave_history],
        "tide_history": [_wave_tide_record_payload(r) for r in wt.tide_history],
    }


def _definitions(defs) -> list:
    return [{"label": d["label"], "aliases": list(d["aliases"])} for d in defs]


def snapshot_payload(model: SharedInputModel, tide_sensor_depth: Optional[float] = None,
                     motion_freshness_seconds: float = DEFAULT_FRESHNESS_SECONDS) -> dict:
    """JSON-ready state; raw messages and last_error are never included."""
    snapshot = model.snapshot()
    weather = snapshot.weather
    weather_payload = None
    if weather is not None:
        weather_payload = {key: getattr(weather, key) for key in _WEATHER_KEYS}
        weather_payload["observed_time"] = weather.observed_at.strftime("%H:%M:%S %d-%b-%Y")
    return {
        "connection_status": snapshot.connection_status,
        "data_age_seconds": _age_seconds(snapshot.last_weather_update_utc),
        "last_update_time": _time_utc(snapshot.last_weather_update_utc),
        "weather": weather_payload,
        "wave_tide": _wave_tide_payload(snapshot.wave_tide),
        "current": _current_payload(snapshot.current),
        "motion": motion_view(snapshot.motion, motion_freshness_seconds),
        "tide_sensor_depth": tide_sensor_depth,
        "parameter_definitions": {
            "wave": _definitions(WAVE_PARAMETER_DEFINITIONS),
            "current": _definitions(CURRENT_PARAMETER_DEFINITIONS),
            "tide": _definitions(TIDE_PARAMETER_DEFINITIONS),
        },
    }


def _handler_type(model: SharedInputModel, tide_sensor_depth: Optional[float],
                  motion_freshness_seconds: float) -> type:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            # Exact match: query strings and other paths are 404.
            if self.path == "/":
                self._send(200, "text/html; charset=utf-8", WEB_DASHBOARD_HTML.encode("utf-8"))
            elif self.path == "/api/state":
                payload = snapshot_payload(model, tide_sensor_depth, motion_freshness_seconds)
                body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
                self._send(200, "application/json; charset=utf-8", body)
            else:
                self._send(404, "text/plain; charset=utf-8", b"Not found")

        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args) -> None:
            pass

    return Handler


class LocalWebDashboard:
    def __init__(self, model: SharedInputModel, bind_address: str, port: int,
                 tide_sensor_depth: Optional[float] = None,
                 motion_freshness_seconds: float = DEFAULT_FRESHNESS_SECONDS):
        self._server = ThreadingHTTPServer(
            (bind_address, port), _handler_type(model, tide_sensor_depth, motion_freshness_seconds))
        self._server.daemon_threads = True
        self._thread = Thread(target=self._server.serve_forever, name="metrtgen2-web-dashboard",
                              daemon=True)

    @property
    def address(self) -> str:
        host, port = self._server.server_address[:2]
        if host in ("0.0.0.0", "::"):
            host = "localhost"
        return f"http://{host}:{port}"

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=2)
