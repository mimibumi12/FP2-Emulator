#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ -x .venv/bin/python ]; then exec .venv/bin/python -u diagnose.py "$@"; fi
exec python3 -u diagnose.py "$@"
