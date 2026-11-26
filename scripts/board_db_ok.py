"""Read-only health check for one board database. Silent when healthy.

    python scripts/board_db_ok.py <board-slug>     # exit 0 silent, exit 1 with the reason

Every board report wrapper calls this before it decides what to say, so "the database is
broken" can never render as "nothing to report". That equivalence is how a board goes quiet
for a day while every cron looks healthy.
"""
from __future__ import annotations

import os
import sqlite3
import sys

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: board_db_ok.py <board-slug>")
        return 2
    slug = sys.argv[1]
    db = os.path.join(H, "kanban", "boards", slug, "kanban.db")
    if not os.path.exists(db):
        print(f"BOARD DB MISSING: {db} - the board directory is gone, not empty")
        return 1
    try:
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            rows = conn.execute("SELECT count(*) FROM tasks").fetchone()[0]
        finally:
            conn.close()
    except sqlite3.Error as exc:
        print(f"BOARD DB UNREADABLE: {db} - {type(exc).__name__}: {exc}")
        return 1
    if rows is None:
        print(f"BOARD DB UNREADABLE: {db} - tasks table returned nothing")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
