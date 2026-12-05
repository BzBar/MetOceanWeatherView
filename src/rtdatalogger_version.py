"""MetOceanVersion check shared by the RTDataLogger payload formatters (SPEC 8.3)."""
from __future__ import annotations

MIN_VERSION = (4, 0, 0, 0)


def require_version(version) -> None:
    """Raise ValueError unless `version` is "a.b.c.d" and >= 4.0.0.0."""
    try:
        parts = tuple(int(p) for p in str(version).strip().split("."))
    except ValueError:
        raise ValueError(f"invalid MetOceanVersion {version!r}") from None
    if version is None or len(parts) != 4:
        raise ValueError(f"invalid MetOceanVersion {version!r}")
    if parts < MIN_VERSION:
        raise ValueError(f"MetOceanVersion {version} < 4.0.0.0 is not supported")
