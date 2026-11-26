#!/usr/bin/env bash
# Pool health refresh: probe every model, then re-shape every profile's chain from the result.
#
# Why a timer: the chains are written into 19 config files, so "dynamic order" only happens
# when something re-runs the sync. Without this, a model that 429s at 09:00 is still first in
# line at 15:00 and every worker pays a wasted hop forever.
#
# Silent on success (no_agent cron: empty stdout sends nothing). Prints only when the pool's
# shape actually changed or the probe failed, so a 30-minute job costs no noise.
set -u
H="${LOCALAPPDATA:-$HOME/AppData/Local}/hermes"
PY=""
for d in "$H/tools"/python-*; do
  [ -x "$d/python.exe" ] && PY="$d/python.exe"
done
[ -z "$PY" ] && PY="$(command -v python || true)"
[ -z "$PY" ] && { echo "FATAL: no python"; exit 1; }
cd "$H" || exit 1

LOG="$H/logs/pool-refresh.log"
mkdir -p "$H/logs"

BEFORE="$(sha256sum < "$H/state/pool_health.json" 2>/dev/null | cut -d' ' -f1)"
"$PY" scripts/pool_health.py --quiet >>"$LOG" 2>&1 || { echo "POOL HEALTH probe failed - see $LOG"; exit 1; }
AFTER="$(sha256sum < "$H/state/pool_health.json" 2>/dev/null | cut -d' ' -f1)"

# Re-sync regardless: a cooling model must leave the front of the chain even if the
# health file's hash happens to be unchanged (freshness stamps still move).
CHANGED="$("$PY" scripts/pool_sync.py 2>&1 | grep -E '^rewrote: [1-9]' || true)"

if [ "$BEFORE" != "$AFTER" ] || [ -n "$CHANGED" ]; then
  GOOD="$("$PY" - <<'PY2'
import json, os, time
p = os.path.join(os.environ.get("LOCALAPPDATA",""), "hermes", "state", "pool_health.json")
d = json.load(open(p, encoding="utf-8")).get("models", {})
ok = [v for v in d.values() if v.get("ok")]
print(f"{len(ok)}/{len(d)} answering; slowest healthy {max([v['latency_s'] for v in ok] or [0])}s")
PY2
)"
  printf 'POOL RESHAPED %s\n  %s\n  %s\n' "$(date +%H:%M)" "$CHANGED" "$GOOD"
fi
exit 0
