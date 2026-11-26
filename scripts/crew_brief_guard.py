"""Fail when the crew's role briefs drift between the live copy and the plugin's package.

    python scripts/crew_brief_guard.py          # exit 1 on drift, silent when in sync
    python scripts/crew_brief_guard.py --diff   # show what differs

The crew plugin ships its own copies of the four briefs and installs them into
``roles/crew/briefs``. Editing only one side means either the change never reaches the worker
(live edited, package stale) or the next install silently reverts it (package edited, live
stale). Both are invisible: the role runs, it just runs the older text.
"""
from __future__ import annotations

import difflib
import os
import sys

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE = os.path.join(H, "roles", "crew", "briefs")
PACKED = os.path.join(H, "plugins", "crew", "roles", "briefs")
ROLES = ("coordinator", "worker", "content", "verifier")


def main() -> int:
    show = "--diff" in sys.argv
    drift = []
    for role in ROLES:
        name = role + ".md"
        live = os.path.join(LIVE, name)
        packed = os.path.join(PACKED, name)
        if not os.path.exists(live) or not os.path.exists(packed):
            drift.append((name, "missing on " + ("live" if not os.path.exists(live) else "package")))
            continue
        a = open(live, encoding="utf-8", errors="ignore").read().splitlines()
        b = open(packed, encoding="utf-8", errors="ignore").read().splitlines()
        if a != b:
            drift.append((name, f"{len(a)} live lines vs {len(b)} packaged"))

    if not drift:
        return 0
    for name, why in drift:
        print(f"DRIFT {name}: {why}")
        if show:
            a = open(os.path.join(LIVE, name), encoding="utf-8", errors="ignore").read().splitlines()
            b = open(os.path.join(PACKED, name), encoding="utf-8", errors="ignore").read().splitlines()
            for line in difflib.unified_diff(b, a, "package", "live", lineterm="", n=1):
                print("   " + line)
    print("\nfix: copy the newer side over the other, in both directions, in one step.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
