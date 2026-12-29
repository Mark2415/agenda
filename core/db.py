# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""The only module that opens the database: Turso when its address is set, else a local SQLite file."""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Iterator

from core import turso
from core.errors import DatabaseUnavailable

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "database" / "schema.sql"  # always the newest version
MIGRATIONS = ROOT / "database" / "migrations"
VERSION = 4
_checked: set[str] = set()


def setting(name: str, env_file: Path = ROOT / ".env") -> str | None:
    """A real environment variable wins over the .env file. Empty means not set."""
    if value := os.environ.get(name):
        return value
    if env_file.exists():
        # utf-8-sig: Notepad may add a byte order mark.
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == name:
                return value.strip().strip("\"'") or None
    return None


def db_path() -> Path:
    """Default location is outside OneDrive, which can lock or duplicate a file being written."""
    if custom := setting("AGENDA_DB_PATH"):
        return ROOT / custom  # an absolute path stays as it is
    base = os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share"
    return Path(base) / "agenda" / "agenda.db"


def turso_url() -> str | None:
    return setting("TURSO_DATABASE_URL")


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    if path is None and (url := turso_url()):
        return connect_turso(url, setting("TURSO_AUTH_TOKEN"))
    target = Path(path) if path else db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    # isolation_level=None: transactions are explicit, through transaction() below.
    con = sqlite3.connect(target, timeout=15, isolation_level=None)
    try:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        _prepare(con, target)
    except BaseException:
        con.close()
        raise
    return con


def connect_turso(url: str, token: str | None) -> turso.Connection:
    if not token:
        raise DatabaseUnavailable("TURSO_AUTH_TOKEN belum diisi.")
    con = turso.Connection(url, token)
    # Each check is a trip over the network, so once per run of the app is enough.
    if url not in _checked:
        if con.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
            raise RuntimeError("Database Turso ini tidak menjaga foreign key, jadi tidak aman dipakai.")
        _prepare(con, None)
        _checked.add(url)
    return con


@contextmanager
def session(path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    con = connect(path)
    try:
        yield con
    finally:
        con.close()


@contextmanager
def transaction(con: sqlite3.Connection) -> Iterator[None]:
    # IMMEDIATE takes the write lock first, so checks made inside stay true until commit.
    con.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        # A lost connection already undid the changes; the first error is the one to report.
        with suppress(sqlite3.Error, DatabaseUnavailable):
            con.execute("ROLLBACK")
        raise
    con.execute("COMMIT")


def _version(con: sqlite3.Connection) -> int:
    """0: empty. Version 1 was made before the number was stored, so its tables give it away."""
    if isinstance(con, turso.Connection):  # PRAGMA user_version is read-only there
        if con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_version'").fetchone() is None:
            return 0
        return con.execute("SELECT version FROM schema_version").fetchone()[0]
    stored = con.execute("PRAGMA user_version").fetchone()[0]
    if stored:
        return stored
    return int(con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'roles'").fetchone() is not None)


def _prepare(con: sqlite3.Connection, target: Path | None) -> None:
    """Create the tables, or bring an older database up to date, after copying it if it is a file."""
    version = _version(con)
    if version == VERSION:
        return
    if version > VERSION:
        raise RuntimeError(f"{target or 'Database Turso'} dibuat oleh versi aplikasi yang lebih baru.")
    if version and target:
        _backup(con, target.with_name(f"{target.name}.v{version}.bak"))
    with transaction(con):
        # Read again: another session may have done this while we waited for the lock.
        version = _version(con)
        if version == 0:
            _run_script(con, SCHEMA)
        else:
            for number in range(version + 1, VERSION + 1):
                _run_script(con, next(MIGRATIONS.glob(f"{number:03}_*.sql")))
        if target:
            con.execute(f"PRAGMA user_version = {VERSION}")
        else:
            con.execute_all([("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)", ()),
                             ("DELETE FROM schema_version", ()),
                             ("INSERT INTO schema_version VALUES (?)", (VERSION,))])


def _backup(con: sqlite3.Connection, target: Path) -> None:
    if target.exists():  # keep the oldest copy: it is the one from before any change
        return
    partial = target.with_name(target.name + ".tmp")
    copy = sqlite3.connect(partial)
    try:
        con.backup(copy)
    finally:
        copy.close()
    partial.replace(target)


def _run_script(con: sqlite3.Connection, path: Path) -> None:
    # executescript() would commit our transaction, so statements run one by one.
    statements, statement = [], ""
    for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            statements.append((statement, ()))
            statement = ""
    if isinstance(con, turso.Connection):  # one trip, to stay inside the time a transaction may take there
        con.execute_all(statements)
        return
    for sql, params in statements:
        con.execute(sql, params)
