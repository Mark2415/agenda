# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Activity log for Admins. Entries older than a day are deleted."""
from __future__ import annotations

import sqlite3

from core import clock
from core.access import require

KEEP_HOURS = 24


def add(con: sqlite3.Connection, user_id: int, action: str) -> None:
    """Call inside the transaction of the change itself, so a change that fails leaves no entry."""
    _delete_old(con)
    con.execute("INSERT INTO activity_logs (user_id, action, created_at) VALUES (?, ?, ?)", (user_id, action, clock.utc_now()))


def by_hour(con: sqlite3.Connection, user_id: int) -> dict[str, list[dict]]:
    """Newest first. The key is the WIB hour in which the entries were made."""
    require(con, user_id, "user.manage")
    _delete_old(con)
    hours: dict[str, list[dict]] = {}
    for r in con.execute("""SELECT l.action, l.created_at, u.full_name, u.username FROM activity_logs l
                            JOIN users u ON u.id = l.user_id ORDER BY l.created_at DESC, l.id DESC"""):
        when = clock.to_wib(r["created_at"])
        hours.setdefault(f"{when[:-3]}:00", []).append({**dict(r), "time": when[-5:]})
    return hours


def _delete_old(con: sqlite3.Connection) -> None:
    con.execute("DELETE FROM activity_logs WHERE created_at <= ?", (clock.utc_now(-KEEP_HOURS * 60),))
