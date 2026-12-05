"""Fail-closed RTDataLogger safety gate for TestMode 0 (SPEC 8.4, 2.7 constraint 4).

Only the exact TEST host is allowed; PROD is never in the allow-list and there is no override.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from rtdatalogger_version import require_version

TEST_HOSTS = frozenset({"api-test.example.invalid"})
# Client-type marker required by VerifyClient(MetOceanRT); not a credential (SPEC 8.1).
METOCEANRT_CLIENT_ID = "F83BE85D-EC56-4FAE-8A01-F78884BAFAD3"


@dataclass(frozen=True)
class GateResult:
    passed: bool
    reasons: list = field(default_factory=list)


def _url_reasons(url: str) -> list:
    if any(c.isspace() or not c.isprintable() for c in url):
        return ["WebSvcURL contains whitespace or control characters"]
    try:
        parts = urlsplit(url)
    except ValueError:
        return ["WebSvcURL is not a valid URL"]
    reasons = []
    if parts.scheme != "https":
        reasons.append("WebSvcURL scheme must be https")
    if "@" in parts.netloc:
        reasons.append("WebSvcURL must not contain user info")
    if (parts.hostname or "") not in TEST_HOSTS:
        reasons.append(f"WebSvcURL host {parts.hostname!r} is not the TEST host")
    try:
        port = parts.port
    except ValueError:
        port = -1
    if port not in (None, 443):
        reasons.append("WebSvcURL port must be absent or 443")
    if parts.path not in ("", "/"):
        reasons.append("WebSvcURL path must be empty or /")
    if parts.query or parts.fragment or "?" in url or "#" in url:
        reasons.append("WebSvcURL must not contain a query or fragment")
    return reasons


def _writable_dir(path: Path) -> bool:
    path = Path(path).absolute()
    while not path.exists() and path != path.parent:
        path = path.parent
    return path.is_dir() and os.access(path, os.W_OK | os.X_OK)


def evaluate_gate(opt_in, amol, client_id, dll_folder, logging_dir) -> GateResult:
    reasons = []
    if opt_in is not True:
        reasons.append("[RTDataLogger] Enabled is not 1")
    if amol is None:
        reasons.append("[AMOL] section missing")
    else:
        reasons += _url_reasons(amol.web_svc_url or "")
        if amol.test_mode != 0:
            reasons.append(f"TestMode must be 0 (got {amol.test_mode})")
        try:
            require_version(amol.met_ocean_version)
        except ValueError as exc:
            reasons.append(f"MetOceanVersion: {exc}")
        if not isinstance(amol.location_id, int) or amol.location_id <= 0:
            reasons.append("LocationID must be > 0")
    if str(client_id).upper() != METOCEANRT_CLIENT_ID:
        reasons.append("client GUID is not the MetOceanRT type")
    for name in ("RTDataLogger4.dll", "host.config"):
        if not (Path(dll_folder) / name).is_file():
            reasons.append(f"{name} missing in DllFolder")
    if not _writable_dir(logging_dir):
        reasons.append("LoggingDir (or its nearest existing parent) is not a writable directory")
    return GateResult(not reasons, reasons)
