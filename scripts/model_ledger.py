"""Who actually answered the fleet's turns — measured, not assumed.

    python scripts/model_ledger.py            # last 7 days, every profile + main
    python scripts/model_ledger.py --days 30
    python scripts/model_ledger.py --worst    # only the local-fallback share, one line

Why: the pool work optimises which model *should* answer. This reads the model that *did*
answer for every session on this box. If a third of the cards ran on the 9B local model, the
free pool is not working no matter what the config says.

Source: ``sessions.model`` + ``sessions.last_activity_at`` in each profile's state.db.
"""
from __future__ import annotations

import os
import sqlite3
import sys
import time
from collections import Counter, defaultdict

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCAL_MARKERS = ("gguf", "local-llama", "Qwen", "heretic", "llama.cpp")


def _dbs() -> list[tuple[str, str]]:
    out = [("main", os.path.join(H, "state.db"))]
    profiles = os.path.join(H, "profiles")
    if os.path.isdir(profiles):
        for name in sorted(os.listdir(profiles)):
            db = os.path.join(profiles, name, "state.db")
            if os.path.exists(db):
                out.append((name, db))
    return [(n, p) for n, p in out if os.path.exists(p)]


def _rows(db: str, since: float) -> list[tuple[str, str]]:
    try:
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    except sqlite3.Error:
        return []
    try:
        return conn.execute(
            "SELECT model, profile_name FROM sessions "
            "WHERE last_activity_at >= ? AND model IS NOT NULL",
            (since,),
        ).fetchall()
    except sqlite3.Error:
        return []
    finally:
        conn.close()


def main() -> int:
    days = 7
    if "--days" in sys.argv:
        days = int(sys.argv[sys.argv.index("--days") + 1])
    since = time.time() - days * 86400
    worst_only = "--worst" in sys.argv

    per_model: Counter = Counter()
    per_profile: dict[str, Counter] = defaultdict(Counter)
    for name, db in _dbs():
        for model, _profile in _rows(db, since):
            per_model[model] += 1
            per_profile[name][model] += 1

    total = sum(per_model.values())
    local = sum(n for m, n in per_model.items()
                if any(tok.lower() in (m or "").lower() for tok in LOCAL_MARKERS))
    share = (100.0 * local / total) if total else 0.0

    if worst_only:
        print(f"local-fallback share over {days}d: {local}/{total} turns ({share:.1f}%)")
        return 0

    print(f"turns in the last {days} days: {total}")
    print(f"local-fallback share: {local} ({share:.1f}%)"
          + ("   <-- pool is not being used" if share > 15 else ""))
    print("\ntop models:")
    for model, n in per_model.most_common(12):
        flag = "  LOCAL" if any(t.lower() in (model or "").lower() for t in LOCAL_MARKERS) else ""
        print(f"  {n:5d}  {model}{flag}")
    print("\nper profile (top model):")
    for name, counts in sorted(per_profile.items()):
        model, n = counts.most_common(1)[0]
        print(f"  {name:20} {n:4d} turns  mostly {model}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
