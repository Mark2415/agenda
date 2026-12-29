# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Projects, their look, their PIC and members, and the role tree."""
from __future__ import annotations

import re
import sqlite3

from core import colors
from core.access import ADMIN_LEVEL, get_actor, is_member, require, role_permissions
from core.db import transaction
from core.errors import AgendaError, PermissionDenied


def managed_projects(con: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    """Projects the user leads; all of them for an admin."""
    actor = get_actor(con, user_id)
    if "task.manage" not in actor.permissions:
        return []
    return con.execute("""SELECT p.id, p.name, p.pic_id, p.code, p.color, u.full_name AS pic FROM projects p LEFT JOIN users u ON u.id = p.pic_id
                          WHERE :all OR p.pic_id = :uid ORDER BY p.name""",
                       {"all": actor.is_admin, "uid": user_id}).fetchall()


def joined_projects(con: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    get_actor(con, user_id)
    return con.execute("""SELECT p.id, p.name FROM projects p JOIN project_members m ON m.project_id = p.id
                          WHERE m.user_id = ? ORDER BY p.name""", (user_id,)).fetchall()


def members(con: sqlite3.Connection, user_id: int, project_id: int) -> list[sqlite3.Row]:
    require(con, user_id, "task.manage", project_id)
    return con.execute("""SELECT u.id, u.full_name, u.username FROM project_members m JOIN users u ON u.id = m.user_id
                          WHERE m.project_id = ? AND u.is_active = 1 ORDER BY u.full_name""", (project_id,)).fetchall()


def possible_pics(con: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    require(con, user_id, "project.manage")
    rows = con.execute("SELECT id, full_name, username, role_id FROM users WHERE is_active = 1 ORDER BY full_name").fetchall()
    return [r for r in rows if "task.manage" in role_permissions(con, r["role_id"])]


def active_users(con: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    require(con, user_id, "project.manage")
    return con.execute("SELECT id, full_name, username FROM users WHERE is_active = 1 ORDER BY full_name").fetchall()


def create_project(con: sqlite3.Connection, user_id: int, name: str, pic_id: int | None) -> int:
    name = name.strip()
    if not 1 <= len(name) <= 100:
        raise AgendaError("Nama proyek wajib diisi, maksimal 100 karakter.")
    with transaction(con):
        require(con, user_id, "project.manage")
        if con.execute("SELECT 1 FROM projects WHERE lower(name) = lower(?)", (name,)).fetchone():
            raise AgendaError("Nama proyek sudah dipakai.")
        _check_pic(con, pic_id)
        return con.execute("INSERT INTO projects (name, pic_id, code) VALUES (?, ?, ?)",
                           (name, pic_id, _new_code(con, name))).lastrowid


def styles(con: sqlite3.Connection, user_id: int) -> dict[int, dict]:
    """How each project this user can see should look to them: their own choice, else the PIC's default."""
    actor = get_actor(con, user_id)
    rows = con.execute(
        """SELECT p.id, p.name, coalesce(s.code, p.code) AS code, coalesce(s.color, p.color) AS color, s.text_color,
                  p.code AS default_code, p.color AS default_color
           FROM projects p LEFT JOIN user_project_styles s ON s.project_id = p.id AND s.user_id = :uid
           WHERE :all OR p.pic_id = :uid OR EXISTS
                 (SELECT 1 FROM project_members m WHERE m.project_id = p.id AND m.user_id = :uid)
           ORDER BY p.name COLLATE NOCASE""",
        {"uid": user_id, "all": actor.is_admin})
    return {r["id"]: {**dict(r), "text_color": r["text_color"] or colors.readable_on(r["color"])} for r in rows}


def set_default_style(con: sqlite3.Connection, user_id: int, project_id: int, code: str, color: str) -> None:
    code, color = colors.code(code), colors.color(color)
    with transaction(con):
        require(con, user_id, "task.manage", project_id)
        if con.execute("SELECT 1 FROM projects WHERE code = ? AND id <> ?", (code, project_id)).fetchone():
            raise AgendaError("Kode ini sudah dipakai proyek lain.")
        con.execute("UPDATE projects SET code = ?, color = ? WHERE id = ?", (code, color, project_id))


def set_my_style(con: sqlite3.Connection, user_id: int, project_id: int, code: str, color: str, text_color: str) -> None:
    code, color, text_color = colors.code(code), colors.color(color), colors.color(text_color)
    colors.check_readable(text_color, color, "bar proyek")
    with transaction(con):
        default = styles(con, user_id).get(project_id)
        if default is None:
            raise PermissionDenied()
        # Values equal to the default stay NULL, so a later change by the PIC still reaches this user.
        own_code = code if code != default["default_code"] else None
        own_color = color if color != default["default_color"] else None
        own_text = text_color if text_color != colors.readable_on(color) else None
        con.execute("DELETE FROM user_project_styles WHERE user_id = ? AND project_id = ?", (user_id, project_id))
        if own_code or own_color or own_text:
            con.execute("INSERT INTO user_project_styles (user_id, project_id, code, color, text_color) VALUES (?, ?, ?, ?, ?)",
                        (user_id, project_id, own_code, own_color, own_text))


def reset_my_style(con: sqlite3.Connection, user_id: int, project_id: int) -> None:
    get_actor(con, user_id)
    con.execute("DELETE FROM user_project_styles WHERE user_id = ? AND project_id = ?", (user_id, project_id))


def set_pic(con: sqlite3.Connection, user_id: int, project_id: int, pic_id: int | None) -> None:
    with transaction(con):
        require(con, user_id, "project.manage")
        _check_pic(con, pic_id)
        if con.execute("UPDATE projects SET pic_id = ? WHERE id = ?", (pic_id, project_id)).rowcount == 0:
            raise AgendaError("Proyek tidak ditemukan.")


def set_members(con: sqlite3.Connection, user_id: int, project_id: int, member_ids: list[int]) -> None:
    """Make the active members exactly this list. Disabled accounts are left as they are."""
    with transaction(con):
        require(con, user_id, "project.manage")
        if con.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
            raise AgendaError("Proyek tidak ditemukan.")
        active = {r["id"]: r["full_name"] for r in con.execute("SELECT id, full_name FROM users WHERE is_active = 1")}
        wanted = set(member_ids)
        if wanted - active.keys():
            raise AgendaError("Ada akun yang tidak aktif atau tidak ditemukan.")
        current = {uid for uid in active if is_member(con, project_id, uid)}
        for uid in current - wanted:
            try:
                con.execute("DELETE FROM project_members WHERE project_id = ? AND user_id = ?", (project_id, uid))
            except sqlite3.IntegrityError as e:
                raise AgendaError(f"{active[uid]} masih punya tugas atau pengajuan di proyek ini, jadi tidak bisa dikeluarkan.") from e
        con.executemany("INSERT INTO project_members (project_id, user_id) VALUES (?, ?)",
                        [(project_id, uid) for uid in wanted - current])


def role_tree(con: sqlite3.Connection, user_id: int) -> dict:
    """Admins, then each project with its PIC and members, then active users in no project."""
    get_actor(con, user_id)
    people = {r["id"]: {"name": r["full_name"], "role": r["role"], "level": r["level"]} for r in con.execute(
        """SELECT u.id, u.full_name, r.name AS role, r.level FROM users u JOIN roles r ON r.id = u.role_id
           WHERE u.is_active = 1 ORDER BY r.level, u.full_name""")}
    placed = {uid for uid, p in people.items() if p["level"] == ADMIN_LEVEL}
    tree = {"admins": [people[uid] for uid in people if uid in placed], "projects": []}
    for project in con.execute("SELECT id, name, pic_id FROM projects ORDER BY name").fetchall():
        ids = [r["user_id"] for r in con.execute("SELECT user_id FROM project_members WHERE project_id = ?", (project["id"],))]
        ids = [uid for uid in people if uid in ids and uid != project["pic_id"]]
        placed.update(ids, [project["pic_id"]])
        tree["projects"].append({"name": project["name"], "pic": people.get(project["pic_id"]),
                                 "members": [people[uid] for uid in ids]})
    tree["others"] = [p for uid, p in people.items() if uid not in placed]
    return tree


def _new_code(con: sqlite3.Connection, name: str) -> str:
    """Initials of the name, with a number when they are taken. The PIC can change it later."""
    words = re.findall(r"[A-Z0-9]+", name.upper())
    base = ("".join(w[0] for w in words) if len(words) > 1 else "".join(words))[:3] or "P"
    taken = {r["code"] for r in con.execute("SELECT code FROM projects")}
    code, number = base, 2
    while code in taken:
        # Shorten the letters when needed, so the code never passes 6 characters.
        code = f"{base[:6 - len(str(number))]}{number}"
        number += 1
    return code


def _check_pic(con: sqlite3.Connection, pic_id: int | None) -> None:
    if pic_id is None:
        return
    row = con.execute("SELECT role_id FROM users WHERE id = ? AND is_active = 1", (pic_id,)).fetchone()
    if row is None or "task.manage" not in role_permissions(con, row["role_id"]):
        raise AgendaError("PIC harus akun aktif dengan role PIC Proyek atau lebih tinggi.")
