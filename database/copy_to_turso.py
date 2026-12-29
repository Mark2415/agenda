# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Copy one local database into an empty Turso database. The local file is not changed.

Run: python -m database.copy_to_turso libsql://NAMA.turso.io [local file]
"""
import getpass
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from core import db
from core.errors import AgendaError

# Parents first, because the server checks foreign keys row by row.
TABLES = ("roles", "role_permissions", "users", "login_locks", "activity_logs", "projects", "project_members",
          "user_project_styles", "tasks", "task_pins", "account_requests", "task_requests", "project_requests")


def copy(source: Path, target) -> dict[str, int]:
    with tempfile.TemporaryDirectory() as folder:
        # Work on a copy, so bringing an older file up to date does not touch the original.
        work = Path(folder) / "copy.db"
        with closing(sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)) as old, closing(sqlite3.connect(work)) as new:
            old.backup(new)
        with db.session(work) as con:
            rows = {t: [tuple(r) for r in con.execute(f"SELECT * FROM {t}")] for t in TABLES}
            columns = {t: [c[1] for c in con.execute(f"PRAGMA table_info({t})")] for t in TABLES}
    if not rows["users"]:
        raise AgendaError(f"{source} belum berisi akun, jadi tidak ada yang disalin.")

    statements = [(f"DELETE FROM {t}", ()) for t in ("role_permissions", "roles")]  # the new database's own defaults
    for t in TABLES:
        insert = f"INSERT INTO {t} ({', '.join(columns[t])}) VALUES ({', '.join('?' * len(columns[t]))})"
        statements += [(insert, row) for row in rows[t]]
    with db.transaction(target):
        if target.execute("SELECT 1 FROM users").fetchone():
            raise AgendaError("Database Turso sudah berisi akun. Penyalinan dibatalkan supaya tidak ada yang tertimpa.")
        target.execute_all(statements)
        for t in TABLES:
            if target.execute(f"SELECT count(*) FROM {t}").fetchone()[0] != len(rows[t]):
                raise AgendaError(f"Jumlah baris {t} tidak sama. Penyalinan dibatalkan.")
    return {t: len(rows[t]) for t in TABLES}


def main() -> None:
    if len(sys.argv) not in (2, 3):
        sys.exit("Cara pakai: python -m database.copy_to_turso libsql://NAMA.turso.io [file database lokal]")
    source = Path(sys.argv[2]) if len(sys.argv) == 3 else db.db_path()
    if not source.is_file():
        sys.exit(f"File tidak ditemukan: {source}")
    print(f"Dari: {source}")
    print(f"Ke  : {sys.argv[1]}")
    try:
        # Typed by hand, so the token is not left in a file or in the terminal history.
        with closing(db.connect_turso(sys.argv[1], getpass.getpass("Token database (tidak tampil saat diketik): ").strip())) as target:
            for table, count in copy(source, target).items():
                print(f"  {table}: {count}")
    except AgendaError as e:
        sys.exit(f"Gagal: {e}")
    print("Selesai. Data lokal tidak berubah.")


if __name__ == "__main__":
    main()
