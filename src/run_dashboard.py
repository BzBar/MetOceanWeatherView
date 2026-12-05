"""Desktop launcher: resolve the INI path and start the PySide6 dashboard (SPEC 6.B §1.1)."""
from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "metrtgen2.ini"


def resolve_config_path() -> Path:
    return Path(os.environ.get("METRTGEN2_CONFIG", DEFAULT_CONFIG_PATH)).expanduser().resolve()


def main() -> None:
    from pyside_dashboard import main as launch_operator_dashboard

    launch_operator_dashboard(resolve_config_path())


if __name__ == "__main__":
    main()
