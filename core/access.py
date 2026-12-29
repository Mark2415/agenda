# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Who may do what: a permission check on the role, then a scope check on the data."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from core.colors import DEFAULT_THEME
from core.errors import AgendaError, PermissionDenied

ADMIN_LEVEL = 1

PERMISSIONS = {
    "user.manage": "Kelola akun",
    "role.manage": "Kelola role dan izin",
    "request.approve": "Acc permohonan akun",
    "presence.view": "Lihat status online",
    "project.manage": "Kelola proyek dan PIC",
    "request.create": "Ajukan akun staff",
    "task.manage": "Tambah dan assign tugas",
    "task.approve": "Acc pengajuan tugas",
    "report.view": "Lihat laporan",
    "task.view": "Lihat tugas",
    "task.progress": "Ubah status tugas",
    "task.pin": "Pin tugas",
    "task.request": "Ajukan tugas",
}

# These apply only to projects the user leads, not to projects they merely belong to.
MANAGER_ONLY = {"request.create", "task.manage", "task.approve", "report.view"}


@dataclass(frozen=True)
class Actor:
    id: int
    username: str
    full_name: str
    role: str
    level: int
    theme: tuple[str, str, str, str]  # page, menu, text, table
    task_view: str
    permissions: frozenset[str]

    @property
    def is_admin(self) -> bool:
        return self.level == ADMIN_LEVEL


def role_permissions(con: sqlite3.Connection, role_id: int) -> frozenset[str]:
    """Own permissions plus those of every role below (a larger level number)."""
    rows = con.execute(
        """SELECT DISTINCT rp.permission FROM role_permissions rp JOIN roles r ON r.id = rp.role_id
           WHERE r.id = :id OR r.level > (SELECT level FROM roles WHERE id = :id)""",
        {"id": role_id},
    )
    return frozenset(r["permission"] for r in rows)


def get_actor(con: sqlite3.Connection, user_id: int) -> Actor:
    """Read fresh each time, so a changed role or a disabled account takes effect at once."""
    row = con.execute(
        """SELECT u.*, r.name AS role, r.level FROM users u JOIN roles r ON r.id = u.role_id
           WHERE u.id = ? AND u.is_active = 1""",
        (user_id,),
    ).fetchone()
    if row is None:
        raise PermissionDenied("Akun tidak aktif. Silakan login lagi.")
    theme = (row["page_color"], row["menu_color"], row["text_color"], row["table_color"])
    # Any other value is an old preset, which no longer exists.
    theme = theme if row["theme"] == "custom" and all(theme) else DEFAULT_THEME
    return Actor(row["id"], row["username"], row["full_name"], row["role"], row["level"],
                 theme, row["task_view"], role_permissions(con, row["role_id"]))


def require(con: sqlite3.Connection, user_id: int, permission: str,
            project_id: int | None = None, task_id: int | None = None) -> Actor:
    actor = get_actor(con, user_id)
    if permission not in actor.permissions:
        raise PermissionDenied()

    assignee_id = None
    if task_id is not None:
        task = con.execute("SELECT project_id, assignee_id FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if task is None:
            raise AgendaError("Tugas tidak ditemukan.")
        project_id, assignee_id = task["project_id"], task["assignee_id"]
    if project_id is None:
        return actor

    project = con.execute("SELECT pic_id FROM projects WHERE id = ?", (project_id,)).fetchone()
    if project is None:
        raise AgendaError("Proyek tidak ditemukan.")
    if actor.is_admin or (project["pic_id"] == actor.id and "task.manage" in actor.permissions):
        return actor
    if permission in MANAGER_ONLY:
        raise PermissionDenied()
    if task_id is not None:
        if assignee_id != actor.id:
            raise PermissionDenied()
    elif not is_member(con, project_id, actor.id):
        raise PermissionDenied()
    return actor


def is_member(con: sqlite3.Connection, project_id: int, user_id: int) -> bool:
    return con.execute("SELECT 1 FROM project_members WHERE project_id = ? AND user_id = ?",
                       (project_id, user_id)).fetchone() is not None
