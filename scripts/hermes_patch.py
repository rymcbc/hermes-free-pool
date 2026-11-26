"""Keep the local Hermes patches applied across `hermes update`.

    python scripts/hermes_patch.py check     # exit 1 if a patch is missing (quiet otherwise)
    python scripts/hermes_patch.py apply     # re-apply every patch that is not in place

Why this exists: the dispatcher's owner-hold guard and the verifier-independence guard are
edits to the Hermes package itself, and `hermes update` restores package files. Without this,
the first update after a pause quietly brings back a dispatcher that spawns on a held board -
the exact failure the patch prevents, invisible until someone checks.

Each patch is a git diff against the package's own checkout in $HERMES_HOME/hermes-agent.
"""
from __future__ import annotations

import os
import subprocess
import sys

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(H, "hermes-agent")
PATCH_DIR = os.path.join(H, "scripts", "patches")

# A patch is "in place" when this marker text is present in the named file.
CHECKS = {
    "kanban_hold_guard.patch": [
        ("hermes_cli/kanban_db_dispatch.py", "def board_hold_reason("),
        ("hermes_cli/kanban_db_dispatch.py", "skipped_verifier_self"),
        ("hermes_cli/kanban_ops.py", "HELD:         board is paused/held by the owner"),
    ],
}


def _markers_ok(name: str) -> tuple[bool, list[str]]:
    missing = []
    for rel, marker in CHECKS.get(name, []):
        path = os.path.join(PKG, rel)
        try:
            text = open(path, encoding="utf-8", errors="ignore").read()
        except OSError:
            missing.append(rel + " (file missing)")
            continue
        if marker not in text:
            missing.append(rel)
    return (not missing), missing


def check(quiet: bool = True) -> int:
    bad = []
    for name in sorted(CHECKS):
        if not os.path.exists(os.path.join(PATCH_DIR, name)):
            bad.append((name, ["patch file missing"]))
            continue
        ok, missing = _markers_ok(name)
        if not ok:
            bad.append((name, missing))
    if not bad:
        if not quiet:
            print(f"{len(CHECKS)} patch(es) in place")
        return 0
    for name, missing in bad:
        print(f"MISSING {name}: {', '.join(missing)}")
    return 1


def apply() -> int:
    rc = 0
    for name in sorted(CHECKS):
        ok, _ = _markers_ok(name)
        if ok:
            continue
        patch_path = os.path.join(PATCH_DIR, name)
        proc = subprocess.run(
            ["git", "apply", "--3way", patch_path],
            cwd=PKG, capture_output=True, text=True,
        )
        if proc.returncode == 0:
            print(f"applied {name}")
        else:
            rc = 1
            print(f"FAILED {name}: {(proc.stderr or proc.stdout).strip()[:300]}")
    if rc == 0:
        ok, bad = True, check(quiet=False)
        return bad
    return rc


if __name__ == "__main__":
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "check").lower()
    if cmd == "apply":
        sys.exit(apply())
    if cmd == "check":
        sys.exit(check())
    print("usage: hermes_patch.py check|apply")
    sys.exit(2)
