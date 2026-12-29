# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""What one user should hear about now. The browser remembers which keys it already showed."""
from __future__ import annotations

import sqlite3
from typing import NamedTuple

from core import accounts, clock, projects, tasks
from core.access import get_actor

DECIDED_DAYS = 7


class Notice(NamedTuple):
    key: str
    title: str
    body: str


def current(con: sqlite3.Connection, user_id: int) -> list[Notice]:
    """Keys hold a time next to the id, because a reset database starts counting ids from 1 again."""
    allowed = get_actor(con, user_id).permissions
    found: list[Notice] = []
    if "task.view" in allowed:
        found += _my_tasks(con, user_id)
    if "task.request" in allowed:
        found += _my_decided_requests(con, user_id)
    if "task.manage" in allowed:
        found += _my_decided_projects(con, user_id)
    if "task.approve" in allowed:
        found += [Notice(f"ask-{r['id']}-{r['created_at']}", "Pengajuan tugas masuk", f"{r['title']} ({r['project']}), dari {r['requester']}")
                  for r in tasks.pending_task_requests(con, user_id) if r["requested_by"] != user_id]
    if "request.approve" in allowed:
        found += [Notice(f"account-{r['id']}-{r['created_at']}", "Permohonan akun masuk", f"{r['full_name']} ({r['project']}), dari {r['requester']}")
                  for r in accounts.list_account_requests(con, user_id) if r["status"] == "pending" and r["requested_by"] != user_id]
    if "project.manage" in allowed:
        found += [Notice(f"project-{r['id']}-{r['created_at']}", "Permintaan proyek masuk", f"{r['project']}, dari {r['requester']}")
                  for r in projects.pending_project_requests(con, user_id)]
    if "user.manage" in allowed:
        found += [Notice(f"lock-{r['id']}-{r['last']}", "Akun terkunci", f"{r['full_name']} ({r['username']}) salah password {accounts.MAX_FAILED_LOGINS} kali")
                  for r in accounts.lock_notices(con, user_id)]
    return found


def _my_tasks(con: sqlite3.Connection, user_id: int) -> list[Notice]:
    today = clock.today().isoformat()
    rows = con.execute(
        """SELECT t.id, t.title, t.due_date, t.created_at, t.created_by, p.name AS project,
                  EXISTS (SELECT 1 FROM task_requests r WHERE r.task_id = t.id AND r.requested_by = :uid) AS proposed
           FROM tasks t JOIN projects p ON p.id = t.project_id
           WHERE t.assignee_id = :uid AND t.status <> 'done' ORDER BY t.id DESC""", {"uid": user_id}).fetchall()
    found = []
    for t in rows:
        text, key = f"{t['title']} ({t['project']})", f"{t['id']}-{t['created_at']}"
        # A task the user made or proposed is not news; an approved proposal has its own notice.
        if t["created_by"] != user_id and not t["proposed"]:
            found.append(Notice(f"task-{key}", "Tugas baru untukmu", text))
        if t["due_date"] == today:
            found.append(Notice(f"due-{key}-{today}", "Tenggat hari ini", text))
    return found


def _my_decided_requests(con: sqlite3.Connection, user_id: int) -> list[Notice]:
    rows = con.execute("""SELECT id, title, status, reason, decided_at FROM task_requests
                          WHERE requested_by = ? AND status <> 'pending' AND decided_by <> requested_by AND decided_at >= ?
                          ORDER BY id DESC""", (user_id, clock.utc_now(-DECIDED_DAYS * 24 * 60)))
    return [Notice(f"decided-{r['id']}-{r['decided_at']}", "Pengajuan di-acc" if r["status"] == "approved" else "Pengajuan ditolak",
                   r["title"] + (f". Alasan: {r['reason']}" if r["reason"] else "")) for r in rows]


def _my_decided_projects(con: sqlite3.Connection, user_id: int) -> list[Notice]:
    since = clock.utc_now(-DECIDED_DAYS * 24 * 60)
    return [Notice(f"lead-{r['id']}-{r['decided_at']}", "Permintaan proyek di-acc" if r["status"] == "approved" else "Permintaan proyek ditolak",
                   r["project"] + (f". Alasan: {r['reason']}" if r["reason"] else ""))
            for r in projects.my_project_requests(con, user_id) if r["status"] != "pending" and r["decided_at"] >= since]
