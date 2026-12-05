#!/usr/bin/env bash
# Run the unittest suite (SPEC 9.1: stdlib unittest, PYTHONPATH=src:tests, offscreen Qt).
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHONPATH=src:tests QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -t tests "$@"
