#!/usr/bin/env bash
# Per-project cron wrapper: watchdog for ultimate-dream ONLY.
# HERMES_BOARD scopes every board walk to this one project, so pausing this job
# cannot touch static-riot.
set -u
# A PAUSED BOARD MUST NOT REPORT. The pause marker freezes dispatch, but a cron that was
# created after the last pause sweep keeps firing - and then "paused" work still talks to the
# owner, which is exactly the bug this guard closes. Silent when the board is held.
BOARD_DIR="${LOCALAPPDATA:-$HOME/AppData/Local}/hermes/kanban/boards/${HERMES_BOARD:-ultimate-dream}"
if [ -f "$BOARD_DIR/.paused" ] || [ -f "$BOARD_DIR/.hold.json" ]; then
  exit 0
fi

H="${LOCALAPPDATA:-$HOME/AppData/Local}/hermes"
PY=""
for d in "$H/tools"/python-*; do
  [ -x "$d/python.exe" ] && PY="$d/python.exe"
done
[ -z "$PY" ] && PY="$(command -v python || true)"
[ -z "$PY" ] && { echo "FATAL: no python"; exit 1; }
export HERMES_BOARD="ultimate-dream"
exec "$PY" "$H/scripts/kanban_watchdog.py"
