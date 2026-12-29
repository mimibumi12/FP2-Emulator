#!/bin/sh
set -eu
cd "$(dirname "$0")"
exec .venv/bin/python -u - <<'PY'
from diagnose import check
record=check('1002','app','menu',shift=3,live=True)
if record['stop']!='timed sample':
    raise SystemExit(f"FP2 VM stopped at {record.get('pc','?')} ({record['stop']})")
PY
