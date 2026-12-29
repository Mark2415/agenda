# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Tasks, staff task proposals, pins and progress reports."""
from __future__ import annotations

import sqlite3
from datetime import date

from core import clock, logs
from core.access import get_actor, is_member, require
from core.db import transaction
from core.errors import AgendaError, PermissionDenied

PRIORITIES = {1: "Tinggi", 2: "Sedang", 3: "Rendah"}
STATUSES = {"todo": "Belum mulai", "in_progress": "Dikerjakan", "done": "Selesai"}
NEXT_STATUS = {"todo": "in_progress", "in_progress": "done", "done": "in_progress"}
SORTS = {
    "due": "t.due_date IS NULL, t.due_date",
    "created": "t.created_at DESC",
    "priority": "t.priority",
    "project": "p.name COLLATE NOCASE, t.due_date IS NULL, t.due_date",
}


def list_tasks(con: sqlite3.Connection, user_id: int, keyword: str = "", sort: str = "due",
               status: str | None = None, project_id: int | None = None) -> list[sqlite3.Row]:
    actor = require(con, user_id, "task.view")
    if sort not in SORTS:
        raise AgendaError("Urutan tidak dikenal.")
    # SORTS is a fixed list, so putting it in the SQL text cannot inject anything.
    return con.execute(
        f"""SELECT t.*, p.name AS project, u.full_name AS assignee, pin.task_id IS NOT NULL AS pinned
            FROM tasks t JOIN projects p ON p.id = t.project_id
            LEFT JOIN users u ON u.id = t.assignee_id
            LEFT JOIN task_pins pin ON pin.task_id = t.id AND pin.user_id = :uid
            WHERE (:all OR (:manager AND p.pic_id = :uid) OR t.assignee_id = :uid)
              AND (instr(lower(t.title), lower(:keyword)) OR instr(lower(p.name), lower(:keyword)))
              AND (:status IS NULL OR t.status = :status)
              AND (:project IS NULL OR t.project_id = :project)
            ORDER BY pinned DESC, {SORTS[sort]}, t.id""",
        {"uid": user_id, "all": actor.is_admin, "manager": "task.manage" in actor.permissions,
         "keyword": keyword.strip(), "status": status, "project": project_id},
    ).fetchall()


def create_task(con: sqlite3.Connection, user_id: int, project_id: int, title: str, description: str = "",
                assignee_id: int | None = None, priority: int = 2, due: date | None = None) -> int:
    title, description = _content(title, description, priority)
    with transaction(con):
        require(con, user_id, "task.manage", project_id)
        task_id = _insert_task(con, user_id, project_id, title, description, assignee_id, priority, due)
        logs.add(con, user_id, f"Tambah tugas: {_label(con, task_id)}")
        return task_id


def update_task(con: sqlite3.Connection, user_id: int, task_id: int, title: str, description: str,
                assignee_id: int | None, priority: int, due: date | None) -> None:
    title, description = _content(title, description, priority)
    with transaction(con):
        require(con, user_id, "task.manage", task_id=task_id)
        old = con.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        # Unchanged values stay allowed: an overdue task must still be editable.
        if assignee_id != old["assignee_id"]:
            _check_assignee(con, old["project_id"], assignee_id)
        if _iso(due) != old["due_date"]:
            _check_due(due)
        con.execute("""UPDATE tasks SET title = ?, description = ?, assignee_id = ?, priority = ?, due_date = ?, updated_at = ?
                       WHERE id = ?""", (title, description, assignee_id, priority, _iso(due), clock.utc_now(), task_id))
        logs.add(con, user_id, f"Ubah tugas: {_label(con, task_id)}")


def delete_task(con: sqlite3.Connection, user_id: int, task_id: int) -> None:
    """Pins go with the task. A proposal it came from stays, as history."""
    with transaction(con):
        require(con, user_id, "task.manage", task_id=task_id)
        logs.add(con, user_id, f"Hapus tugas: {_label(con, task_id)}")
        con.execute("DELETE FROM tasks WHERE id = ?", (task_id,))


def change_status(con: sqlite3.Connection, user_id: int, task_id: int, new_status: str) -> None:
    with transaction(con):
        require(con, user_id, "task.progress", task_id=task_id)
        current = con.execute("SELECT status FROM tasks WHERE id = ?", (task_id,)).fetchone()["status"]
        if NEXT_STATUS[current] != new_status:
            raise AgendaError("Status tugas sudah berubah atau perubahan ini tidak boleh. Muat ulang halaman.")
        con.execute("UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?", (new_status, clock.utc_now(), task_id))
        logs.add(con, user_id, f"Status {STATUSES[new_status]}: {_label(con, task_id)}")


def set_pin(con: sqlite3.Connection, user_id: int, task_id: int, pinned: bool) -> None:
    require(con, user_id, "task.pin", task_id=task_id)
    if pinned:
        con.execute("INSERT OR IGNORE INTO task_pins (user_id, task_id) VALUES (?, ?)", (user_id, task_id))
    else:
        con.execute("DELETE FROM task_pins WHERE user_id = ? AND task_id = ?", (user_id, task_id))


# --- staff proposals ------------------------------------------------------------------------------

def request_task(con: sqlite3.Connection, user_id: int, project_id: int, title: str, description: str = "",
                 priority: int = 2, due: date | None = None) -> int:
    title, description = _content(title, description, priority)
    with transaction(con):
        require(con, user_id, "task.request", project_id)
        if not is_member(con, project_id, user_id):
            raise PermissionDenied("Hanya anggota proyek yang bisa mengajukan tugas.")
        _check_due(due)
        request_id = con.execute("""INSERT INTO task_requests (project_id, requested_by, title, description, priority, due_date)
                                    VALUES (?, ?, ?, ?, ?, ?)""",
                                 (project_id, user_id, title, description, priority, _iso(due))).lastrowid
        logs.add(con, user_id, f"Ajukan tugas: {title}")
        return request_id


def my_task_requests(con: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    get_actor(con, user_id)
    return con.execute("""SELECT r.*, p.name AS project FROM task_requests r JOIN projects p ON p.id = r.project_id
                          WHERE r.requested_by = ? ORDER BY r.id DESC""", (user_id,)).fetchall()


def pending_task_requests(con: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    actor = require(con, user_id, "task.approve")
    return con.execute("""SELECT r.*, p.name AS project, u.full_name AS requester FROM task_requests r
                          JOIN projects p ON p.id = r.project_id JOIN users u ON u.id = r.requested_by
                          WHERE r.status = 'pending' AND (:all OR p.pic_id = :uid) ORDER BY r.id""",
                       {"all": actor.is_admin, "uid": user_id}).fetchall()


def approve_task_request(con: sqlite3.Connection, user_id: int, request_id: int, assignee_id: int | None,
                         priority: int, due: date | None) -> int:
    with transaction(con):
        request = _pending_task_request(con, user_id, request_id)
        _content(request["title"], request["description"], priority)
        task_id = _insert_task(con, user_id, request["project_id"], request["title"], request["description"],
                               assignee_id, priority, due)
        con.execute("UPDATE task_requests SET status = 'approved', decided_by = ?, decided_at = ?, task_id = ? WHERE id = ?",
                    (user_id, clock.utc_now(), task_id, request_id))
        logs.add(con, user_id, f"Acc pengajuan tugas: {_label(con, task_id)}")
        return task_id


def reject_task_request(con: sqlite3.Connection, user_id: int, request_id: int, reason: str) -> None:
    if not reason.strip():
        raise AgendaError("Alasan penolakan wajib diisi.")
    with transaction(con):
        request = _pending_task_request(con, user_id, request_id)
        con.execute("UPDATE task_requests SET status = 'rejected', decided_by = ?, decided_at = ?, reason = ? WHERE id = ?",
                    (user_id, clock.utc_now(), reason.strip(), request_id))
        logs.add(con, user_id, f"Tolak pengajuan tugas: {request['title']}")


# --- report ---------------------------------------------------------------------------------------

def progress(con: sqlite3.Connection, user_id: int, project_id: int | None = None) -> list[dict]:
    """One row per project and assignee. Without project_id: every project the user leads."""
    actor = require(con, user_id, "report.view", project_id)
    rows = con.execute(
        """SELECT p.name AS project, coalesce(u.full_name, '(belum ada penerima)') AS assignee, count(*) AS total,
                  sum(t.status = 'done') AS done, sum(t.status = 'in_progress') AS in_progress,
                  sum(t.status <> 'done' AND t.due_date IS NOT NULL AND t.due_date < :today) AS late
           FROM tasks t JOIN projects p ON p.id = t.project_id LEFT JOIN users u ON u.id = t.assignee_id
           WHERE (:all OR p.pic_id = :uid) AND (:project IS NULL OR p.id = :project)
           GROUP BY p.id, t.assignee_id ORDER BY p.name, assignee""",
        {"today": clock.today().isoformat(), "all": actor.is_admin, "uid": user_id, "project": project_id},
    )
    return [{**dict(r), "percent": percent(r["done"], r["total"])} for r in rows]


def percent(done: int, total: int) -> int | None:
    return round(done * 100 / total) if total else None


# --- helpers --------------------------------------------------------------------------------------

def _pending_task_request(con: sqlite3.Connection, user_id: int, request_id: int) -> sqlite3.Row:
    row = con.execute("SELECT * FROM task_requests WHERE id = ?", (request_id,)).fetchone()
    if row is None:
        raise AgendaError("Pengajuan tidak ditemukan.")
    require(con, user_id, "task.approve", row["project_id"])
    if row["status"] != "pending":
        raise AgendaError("Pengajuan ini sudah diputuskan.")
    return row


def _label(con: sqlite3.Connection, task_id: int) -> str:
    return "{} ({})".format(*con.execute(
        "SELECT t.title, p.name FROM tasks t JOIN projects p ON p.id = t.project_id WHERE t.id = ?", (task_id,)).fetchone())


def _insert_task(con, user_id, project_id, title, description, assignee_id, priority, due) -> int:
    _check_assignee(con, project_id, assignee_id)
    _check_due(due)
    return con.execute("""INSERT INTO tasks (project_id, assignee_id, title, description, priority, due_date, created_by)
                          VALUES (?, ?, ?, ?, ?, ?, ?)""",
                       (project_id, assignee_id, title, description, priority, _iso(due), user_id)).lastrowid


def _check_assignee(con: sqlite3.Connection, project_id: int, assignee_id: int | None) -> None:
    if assignee_id is None:
        return
    active = con.execute("SELECT 1 FROM users WHERE id = ? AND is_active = 1", (assignee_id,)).fetchone()
    if not (active and is_member(con, project_id, assignee_id)):
        raise AgendaError("Penerima harus anggota aktif proyek ini.")


def _check_due(due: date | None) -> None:
    if due is not None and due < clock.today():
        raise AgendaError("Tenggat tidak boleh sebelum hari ini.")


def _content(title: str, description: str, priority: int) -> tuple[str, str]:
    title, description = title.strip(), description.strip()
    if not 1 <= len(title) <= 200:
        raise AgendaError("Judul wajib diisi, maksimal 200 karakter.")
    if len(description) > 5000:
        raise AgendaError("Deskripsi maksimal 5000 karakter.")
    if priority not in PRIORITIES:
        raise AgendaError("Prioritas tidak dikenal.")
    return title, description


def _iso(value: date | None) -> str | None:
    return value.isoformat() if value else None
