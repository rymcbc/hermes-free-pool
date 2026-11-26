"""Prove every board report script distinguishes SHELL SILENCE from a REAL FAILURE.

    python scripts/report_contract_tests.py            # test every cron_*_<board>.sh wrapper
    python scripts/report_contract_tests.py --verbose

The failure this exists for: a report that prints the same line whether the board is empty,
paused, or its database is unreadable. Both look like "nothing to report", so the board goes
quiet and nobody learns it broke. Three checks per script, run against a throwaway board
(``__contract_test__``) so no real board is touched:

    1. PAUSED    board pinned with .paused   -> must print NOTHING and exit 0
    2. BROKEN    no marker, corrupt kanban.db -> must print SOMETHING or exit non-zero
    3. distinct  the two outputs must differ

Exit 0 only when every script passes all three.
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import sys

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(H, "scripts")
BOARDS = os.path.join(H, "kanban", "boards")
PROBE = "__contract_test__"
BOARD_DIR = os.path.join(BOARDS, PROBE)


def _make_board(corrupt: bool) -> None:
    shutil.rmtree(BOARD_DIR, ignore_errors=True)
    os.makedirs(BOARD_DIR, exist_ok=True)
    db = os.path.join(BOARD_DIR, "kanban.db")
    if corrupt:
        with open(db, "wb") as fh:
            fh.write(b"this is not a database\n" * 8)
    else:
        sqlite3.connect(db).close()


def _run(script: str) -> tuple[int, str]:
    env = dict(os.environ)
    env["HERMES_BOARD"] = PROBE
    env["HERMES_KANBAN_BOARD"] = PROBE
    try:
        out = subprocess.run(
            ["bash", os.path.join(SCRIPTS, script)],
            capture_output=True, text=True, env=env, timeout=180,
        )
        return out.returncode, (out.stdout or "") + (out.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "<timeout>"


def main() -> int:
    verbose = "--verbose" in sys.argv
    targets = sorted(s for s in os.listdir(SCRIPTS)
                     if s.startswith("cron_") and s.endswith(".sh"))
    if not targets:
        print("no cron_*_*.sh wrappers found - nothing to test")
        return 0

    failures = 0
    try:
        for script in targets:
            _make_board(corrupt=False)
            open(os.path.join(BOARD_DIR, ".paused"), "w").close()
            rc_paused, out_paused = _run(script)

            _make_board(corrupt=True)
            rc_broken, out_broken = _run(script)

            problems = []
            if out_paused.strip():
                problems.append("speaks on a paused board")
            if rc_paused != 0:
                problems.append(f"paused exit {rc_paused}")
            if not out_broken.strip() and rc_broken == 0:
                problems.append("broken board looks identical to silence")
            if out_paused.strip() == out_broken.strip():
                problems.append("paused and broken outputs are identical")

            if problems:
                failures += 1
                print(f"FAIL {script}")
                for p in problems:
                    print(f"       {p}")
                if verbose:
                    print(f"       paused: exit={rc_paused} bytes={len(out_paused.strip())}")
                    print(f"       broken: exit={rc_broken} bytes={len(out_broken.strip())}")
                    print(f"       broken output: {out_broken.strip()[:220]!r}")
            else:
                print(f"pass {script}  (paused silent, broken speaks, outputs differ)")
    finally:
        shutil.rmtree(BOARD_DIR, ignore_errors=True)

    print(f"\n{len(targets) - failures}/{len(targets)} scripts honour the contract")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
