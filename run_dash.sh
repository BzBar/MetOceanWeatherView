#!/usr/bin/env bash
# macOS analogue of src\run_dash_with_env.bat
cd "$(dirname "$0")"
exec .venv/bin/python src/run_dashboard.py
