#!/usr/bin/env bash
# Board-notice cron wrapper, with the guard that a pause must include.
#
# Install as cron_<function>_<board>.sh and point a no-agent cron job at it. Everything the
# script does is scoped to ONE board via HERMES_BOARD, so pausing one project cannot touch
# another project's notices.
#
# THE GUARD (first block after set -u) is load-bearing:
#   `.paused` freezes the dispatcher tick, but it does NOT stop
#     (a) a manual `hermes kanban dispatch`,
#     (b) crons created after the last pause sweep,
#     (c) any cron still marked enabled.
# A board that reads PAUSED can still have live notice jobs and live workers. Silent exit here is
# what makes "paused" mean paused.
set -u
H="${LOCALAPPDATA:-$HOME/AppData/Local}/hermes"
export HERMES_BOARD="${HERMES_BOARD:-CHANGE_ME_BOARD_SLUG}"

BOARD_DIR="$H/kanban/boards/$HERMES_BOARD"
if [ -f "$BOARD_DIR/.paused" ] || [ -f "$BOARD_DIR/.hold.json" ]; then
  exit 0
fi

# Pick an interpreter: a tools-managed python if present, else PATH python.
PY=""
for d in "$H/tools"/python-*; do
  [ -x "$d/python.exe" ] && PY="$d/python.exe"
done
[ -z "$PY" ] && PY="$(command -v python3 || command -v python || true)"
[ -z "$PY" ] && { echo "FATAL: no python found"; exit 1; }

cd "$H" || exit 1

# Example body — swap in whichever report this job exists to send.
"$PY" scripts/kanban_watchdog.py 2>&1 | tail -40
