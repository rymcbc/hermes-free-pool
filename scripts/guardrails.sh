#!/usr/bin/env bash
# Guard rails: the three checks that catch the failures this fleet actually had.
#
#   1. local Hermes patches still applied   (an update silently reverts the hold guard)
#   2. crew briefs identical in both places  (an install silently reverts the brief text)
#   3. every board report script distinguishes paused / empty / broken
#   4. how much of the fleet actually ran on the local fallback this week
#
# Silent when everything holds: this is a no-agent cron, so empty stdout sends nothing.
set -u
H="${LOCALAPPDATA:-$HOME/AppData/Local}/hermes"
PY=""
for d in "$H/tools"/python-*; do
  [ -x "$d/python.exe" ] && PY="$d/python.exe"
done
[ -z "$PY" ] && PY="$(command -v python3 || command -v python || true)"
[ -z "$PY" ] && { echo "GUARD RAILS: no python found"; exit 1; }
cd "$H" || exit 1

rc=0

out="$("$PY" scripts/hermes_patch.py check 2>&1)"
if [ -n "$out" ]; then
  printf 'LOCAL PATCH MISSING - run: python scripts/hermes_patch.py apply\n%s\n' "$out"
  rc=1
fi

out="$("$PY" scripts/crew_brief_guard.py 2>&1)"
if [ -n "$out" ]; then
  printf 'CREW BRIEF DRIFT\n%s\n' "$out"
  rc=1
fi

out="$("$PY" scripts/report_contract_tests.py 2>&1 | grep -E '^FAIL|honour the contract' | grep -v '18/18' || true)"
if [ -n "$out" ]; then
  printf 'REPORT CONTRACT BROKEN\n%s\n' "$out"
  rc=1
fi

out="$("$PY" scripts/model_ledger.py --days 7 --worst 2>&1)"
case "$out" in
  *"pool is not being used"*) printf 'POOL UNDERUSED\n%s\n' "$out";;
esac

exit $rc
