# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Login, accounts, account requests, roles and online status."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
from datetime import datetime, timezone

from core import clock, colors, logs
from core.access import ADMIN_LEVEL, PERMISSIONS, get_actor, require, role_permissions
from core.db import transaction
from core.errors import AgendaError

MIN_PASSWORD = 8
MAX_FAILED_LOGINS = 3
LOCK_MINUTES = 5
ONLINE_SECONDS = 120
TASK_VIEWS = ("list", "calendar")
STAFF_ROLE_ID = 3
_USERNAME = re.compile(r"[A-Za-z0-9._-]{3,32}")
_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    if len(password) < MIN_PASSWORD:
        raise AgendaError(f"Password minimal {MIN_PASSWORD} karakter.")
    salt = secrets.token_bytes(16)
    return f"scrypt${salt.hex()}${hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT).hex()}"


def verify_password(password: str, stored: str) -> bool:
    _, salt, expected = stored.split("$")
    actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **_SCRYPT)
    return hmac.compare_digest(actual, bytes.fromhex(expected))


_DUMMY_HASH = hash_password(secrets.token_hex(16))


def login(con: sqlite3.Connection, username: str, password: str) -> int:
    row = con.execute("SELECT id, password_hash FROM users WHERE username = ?", (username.strip(),)).fetchone()
    # Always hash, and always give the same message, so neither reveals which usernames exist or are locked.
    valid = verify_password(password, row["password_hash"] if row else _DUMMY_HASH)
    if not (row and _allow_login(con, row["id"], valid)):
        raise AgendaError(f"Login gagal. Periksa username dan password. Salah {MAX_FAILED_LOGINS} kali: "
                          f"akun terkunci {LOCK_MINUTES} menit.")
    return row["id"]


def _allow_login(con: sqlite3.Connection, user_id: int, valid: bool) -> bool:
    """Count failures and lock the account. The state is read inside the transaction, so many guesses
    sent at the same time cannot slip past the limit."""
    with transaction(con):
        user = con.execute("SELECT is_active, failed_logins, locked_until FROM users WHERE id = ?", (user_id,)).fetchone()
        now = clock.utc_now()
        if not user["is_active"] or (user["locked_until"] and user["locked_until"] > now):
            return False
        if valid:
            con.execute("UPDATE users SET failed_logins = 0, locked_until = NULL, last_seen = ? WHERE id = ?", (now, user_id))
            logs.add(con, user_id, "Login")
            return True
        failed = user["failed_logins"] + 1
        if failed < MAX_FAILED_LOGINS:
            con.execute("UPDATE users SET failed_logins = ? WHERE id = ?", (failed, user_id))
            return False
        until = clock.utc_now(LOCK_MINUTES)
        con.execute("UPDATE users SET failed_logins = 0, locked_until = ? WHERE id = ?", (until, user_id))
        con.execute("INSERT INTO login_locks (user_id, locked_at, locked_until) VALUES (?, ?, ?)", (user_id, now, until))
        logs.add(con, user_id, f"Akun terkunci: salah password {MAX_FAILED_LOGINS} kali")
        return False


def lock_notices(con: sqlite3.Connection, user_id: int) -> list[dict]:
    """Locks no Admin has closed yet, one line per account."""
    require(con, user_id, "user.manage")
    now = clock.utc_now()
    rows = con.execute("""SELECT u.id, u.username, u.full_name, u.locked_until, count(*) AS times, max(l.locked_at) AS last
                          FROM login_locks l JOIN users u ON u.id = l.user_id WHERE l.seen_at IS NULL
                          GROUP BY u.id ORDER BY last DESC""")
    return [{**dict(r), "locked": bool(r["locked_until"] and r["locked_until"] > now)} for r in rows]


def close_lock_notice(con: sqlite3.Connection, user_id: int, target_id: int) -> None:
    require(con, user_id, "user.manage")
    con.execute("UPDATE login_locks SET seen_at = ? WHERE user_id = ? AND seen_at IS NULL", (clock.utc_now(), target_id))


def unlock(con: sqlite3.Connection, user_id: int, target_id: int) -> None:
    with transaction(con):
        require(con, user_id, "user.manage")
        con.execute("UPDATE users SET failed_logins = 0, locked_until = NULL WHERE id = ?", (target_id,))
        close_lock_notice(con, user_id, target_id)
        logs.add(con, user_id, f"Buka kunci akun: {_username(con, target_id)}")


def touch(con: sqlite3.Connection, user_id: int) -> None:
    con.execute("UPDATE users SET last_seen = ? WHERE id = ? AND is_active = 1", (clock.utc_now(), user_id))


def is_online(last_seen: str | None, now: datetime | None = None) -> bool:
    if last_seen is None:
        return False
    now = now or datetime.now(timezone.utc)
    return (now - clock.parse_utc(last_seen)).total_seconds() < ONLINE_SECONDS


def presence(con: sqlite3.Connection, user_id: int) -> list[dict]:
    require(con, user_id, "presence.view")
    rows = con.execute("""SELECT u.full_name, r.name AS role, u.last_seen FROM users u JOIN roles r ON r.id = u.role_id
                          WHERE u.is_active = 1 ORDER BY u.last_seen IS NULL, u.last_seen DESC, u.full_name""")
    return [{**dict(r), "online": is_online(r["last_seen"])} for r in rows]


# --- accounts -------------------------------------------------------------------------------------

def has_users(con: sqlite3.Connection) -> bool:
    return con.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None


def create_first_admin(con: sqlite3.Connection, username: str, full_name: str, password: str) -> int:
    password_hash = hash_password(password)
    with transaction(con):
        if has_users(con):
            raise AgendaError("Admin pertama sudah dibuat.")
        new_id = _insert_user(con, username, full_name, password_hash, 1)
        logs.add(con, new_id, "Buat Admin pertama")
        return new_id


def create_user(con: sqlite3.Connection, user_id: int, username: str, full_name: str, password: str, role_id: int) -> int:
    password_hash = hash_password(password)
    with transaction(con):
        require(con, user_id, "user.manage")
        new_id = _insert_user(con, username, full_name, password_hash, role_id)
        logs.add(con, user_id, f"Buat akun: {_username(con, new_id)}")
        return new_id


def list_users(con: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    require(con, user_id, "user.manage")
    return con.execute("""SELECT u.id, u.username, u.full_name, u.is_active, u.role_id, r.name AS role
                          FROM users u JOIN roles r ON r.id = u.role_id ORDER BY r.level, u.full_name""").fetchall()


def update_user(con: sqlite3.Connection, user_id: int, target_id: int, full_name: str, role_id: int, active: bool) -> None:
    with transaction(con):
        require(con, user_id, "user.manage")
        if con.execute("SELECT 1 FROM users WHERE id = ?", (target_id,)).fetchone() is None:
            raise AgendaError("Akun tidak ditemukan.")
        _role(con, role_id)
        leads = con.execute("SELECT name FROM projects WHERE pic_id = ?", (target_id,)).fetchone()
        if leads and not (active and "task.manage" in role_permissions(con, role_id)):
            raise AgendaError(f"Akun ini masih PIC proyek {leads['name']}. Ganti PIC proyek itu dulu.")
        con.execute("UPDATE users SET full_name = ?, role_id = ?, is_active = ? WHERE id = ?",
                    (_name(full_name), role_id, int(active), target_id))
        admins = con.execute("""SELECT count(*) FROM users u JOIN roles r ON r.id = u.role_id
                                WHERE u.is_active = 1 AND r.level = ?""", (ADMIN_LEVEL,)).fetchone()[0]
        if admins == 0:
            raise AgendaError("Harus ada minimal satu Admin aktif.")
        logs.add(con, user_id, f"Ubah akun: {_username(con, target_id)}")


def reset_password(con: sqlite3.Connection, user_id: int, target_id: int, password: str) -> None:
    password_hash = hash_password(password)
    with transaction(con):
        require(con, user_id, "user.manage")
        if con.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, target_id)).rowcount == 0:
            raise AgendaError("Akun tidak ditemukan.")
        con.execute("UPDATE users SET failed_logins = 0, locked_until = NULL WHERE id = ?", (target_id,))
        logs.add(con, user_id, f"Reset password: {_username(con, target_id)}")


def change_password(con: sqlite3.Connection, user_id: int, current: str, new: str) -> None:
    get_actor(con, user_id)
    stored = con.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()[0]
    if not verify_password(current, stored):
        raise AgendaError("Password lama salah.")
    password_hash = hash_password(new)
    with transaction(con):
        con.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))
        logs.add(con, user_id, "Ganti password sendiri")


def save_preferences(con: sqlite3.Connection, user_id: int, theme: tuple[str, str, str, str], task_view: str) -> None:
    """theme is (page, menu, text, table)."""
    get_actor(con, user_id)
    if task_view not in TASK_VIEWS:
        raise AgendaError("Pilihan tampilan tidak dikenal.")
    page, menu, text, table = map(colors.color, theme)
    colors.check_readable(text, page, "halaman")
    con.execute("""UPDATE users SET theme = 'custom', page_color = ?, menu_color = ?, text_color = ?, table_color = ?,
                   task_view = ? WHERE id = ?""", (page, menu, text, table, task_view, user_id))


# --- account requests -----------------------------------------------------------------------------

def request_account(con: sqlite3.Connection, user_id: int, project_id: int, username: str, full_name: str) -> int:
    with transaction(con):
        require(con, user_id, "request.create", project_id)
        username = _free_username(con, username)
        if con.execute("SELECT 1 FROM account_requests WHERE username = ? AND status = 'pending'", (username,)).fetchone():
            raise AgendaError("Username ini sudah diajukan dan masih menunggu.")
        new_id = con.execute("INSERT INTO account_requests (project_id, requested_by, username, full_name) VALUES (?, ?, ?, ?)",
                             (project_id, user_id, username, _name(full_name))).lastrowid
        logs.add(con, user_id, f"Ajukan akun: {username}")
        return new_id


def list_account_requests(con: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    """Approvers see every request; others see the ones they made."""
    actor = get_actor(con, user_id)
    if not actor.permissions & {"request.approve", "request.create"}:
        require(con, user_id, "request.create")
    return con.execute("""SELECT a.*, p.name AS project, u.full_name AS requester FROM account_requests a
                          JOIN projects p ON p.id = a.project_id JOIN users u ON u.id = a.requested_by
                          WHERE :all OR a.requested_by = :uid ORDER BY a.status <> 'pending', a.id DESC""",
                       {"all": "request.approve" in actor.permissions, "uid": user_id}).fetchall()


def approve_account(con: sqlite3.Connection, user_id: int, request_id: int, username: str, password: str) -> int:
    password_hash = hash_password(password)
    with transaction(con):
        request = _pending_account(con, user_id, request_id)
        new_id = _insert_user(con, username, request["full_name"], password_hash, STAFF_ROLE_ID)
        con.execute("INSERT INTO project_members (project_id, user_id) VALUES (?, ?)", (request["project_id"], new_id))
        con.execute("UPDATE account_requests SET status = 'approved', decided_by = ?, decided_at = ? WHERE id = ?",
                    (user_id, clock.utc_now(), request_id))
        logs.add(con, user_id, f"Acc permohonan akun: {_username(con, new_id)}")
        return new_id


def reject_account(con: sqlite3.Connection, user_id: int, request_id: int, reason: str) -> None:
    with transaction(con):
        request = _pending_account(con, user_id, request_id)
        con.execute("UPDATE account_requests SET status = 'rejected', decided_by = ?, decided_at = ?, reason = ? WHERE id = ?",
                    (user_id, clock.utc_now(), _reason(reason), request_id))
        logs.add(con, user_id, f"Tolak permohonan akun: {request['username']}")


# --- roles ----------------------------------------------------------------------------------------

def list_roles(con: sqlite3.Connection) -> list[sqlite3.Row]:
    return con.execute("SELECT id, name, level FROM roles ORDER BY level, id").fetchall()


def create_role(con: sqlite3.Connection, user_id: int, name: str, level: int, permissions: list[str]) -> int:
    if level <= ADMIN_LEVEL:
        raise AgendaError("Level 1 khusus Admin. Pakai level 2 atau lebih besar.")
    if unknown := set(permissions) - set(PERMISSIONS):
        raise AgendaError(f"Izin tidak dikenal: {', '.join(sorted(unknown))}.")
    name = _name(name)
    with transaction(con):
        require(con, user_id, "role.manage")
        if con.execute("SELECT 1 FROM roles WHERE lower(name) = lower(?)", (name,)).fetchone():
            raise AgendaError("Nama role sudah dipakai.")
        role_id = con.execute("INSERT INTO roles (name, level) VALUES (?, ?)", (name, level)).lastrowid
        con.executemany("INSERT INTO role_permissions (role_id, permission) VALUES (?, ?)",
                        [(role_id, p) for p in sorted(set(permissions))])
        logs.add(con, user_id, f"Buat role: {name}")
        return role_id


# --- helpers --------------------------------------------------------------------------------------

def _pending_account(con: sqlite3.Connection, user_id: int, request_id: int) -> sqlite3.Row:
    require(con, user_id, "request.approve")
    row = con.execute("SELECT * FROM account_requests WHERE id = ? AND status = 'pending'", (request_id,)).fetchone()
    if row is None:
        raise AgendaError("Permohonan tidak ada atau sudah diputuskan.")
    return row


def _insert_user(con: sqlite3.Connection, username: str, full_name: str, password_hash: str, role_id: int) -> int:
    _role(con, role_id)
    return con.execute("INSERT INTO users (username, full_name, password_hash, role_id) VALUES (?, ?, ?, ?)",
                       (_free_username(con, username), _name(full_name), password_hash, role_id)).lastrowid


def _username(con: sqlite3.Connection, user_id: int) -> str:
    row = con.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise AgendaError("Akun tidak ditemukan.")
    return row["username"]


def _free_username(con: sqlite3.Connection, username: str) -> str:
    username = username.strip()
    if not _USERNAME.fullmatch(username):
        raise AgendaError("Username 3-32 karakter: huruf, angka, titik, garis bawah, atau strip.")
    if con.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
        raise AgendaError("Username tidak tersedia.")
    return username


def _role(con: sqlite3.Connection, role_id: int) -> None:
    if con.execute("SELECT 1 FROM roles WHERE id = ?", (role_id,)).fetchone() is None:
        raise AgendaError("Role tidak ditemukan.")


def _name(value: str) -> str:
    value = value.strip()
    if not 1 <= len(value) <= 100:
        raise AgendaError("Nama wajib diisi, maksimal 100 karakter.")
    return value


def _reason(value: str) -> str:
    if not value.strip():
        raise AgendaError("Alasan penolakan wajib diisi.")
    return value.strip()
