# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Runs every core test again on a libSQL server (the software behind Turso).

Skipped unless TURSO_TEST_URL is set, for example http://127.0.0.1:8080 of a local sqld. Its data is wiped.
"""
import os
import sqlite3
import unittest
from pathlib import Path
from unittest import mock

from core import accounts, db, projects, tasks, turso
from core.errors import AgendaError, DatabaseUnavailable
from database import copy_to_turso
from tests import test_core

URL = os.environ.get("TURSO_TEST_URL", "")


def wipe() -> None:
    db._checked.clear()
    con = turso.Connection(URL, "test")
    names = [r["name"] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
    con.execute_all([("PRAGMA foreign_keys = OFF", ()), *((f"DROP TABLE {n}", ()) for n in names)])


@unittest.skipUnless(URL.startswith(("http://127.0.0.1:", "http://localhost:")), "needs a local test server")
class TursoTest(test_core.CoreTest):
    def setUp(self):
        wipe()
        real = db.connect
        # The tests that open an old file keep using files; everything else goes to the server.
        patch = mock.patch.object(db, "connect", lambda path=None: db.connect_turso(URL, "test")
                                  if path is None or path == getattr(self, "path", path) else real(path))
        patch.start()
        self.addCleanup(patch.stop)
        super().setUp()

    @staticmethod
    def columns(con):
        found = test_core.CoreTest.columns(con)
        found.pop("schema_version", None)
        return found

    def test_newer_database_is_refused(self):
        self.con.execute("UPDATE schema_version SET version = 99")
        db._checked.clear()
        with self.assertRaises(RuntimeError):
            db.connect_turso(URL, "test")

    def test_upgrade_on_the_server(self):
        self.con.execute_all([("DROP TABLE activity_logs", ()), ("DROP TABLE project_requests", ()),
                              ("UPDATE schema_version SET version = 3", ())])
        db._checked.clear()
        con = db.connect_turso(URL, "test")
        self.assertEqual(db._version(con), db.VERSION)
        tasks.create_task(con, self.pic, self.project, "Setelah migrasi")

    def test_repeated_reads_stay_correct(self):
        other = db.connect_turso(URL, "test")
        count = lambda con: con.execute("SELECT count(*) FROM tasks").fetchone()[0]
        self.assertEqual((count(self.con), count(other)), (0, 0))
        self.task()
        self.assertEqual(count(self.con), 1)  # its own change shows at once
        with db.transaction(other):  # and a transaction never trusts an earlier answer
            self.assertEqual(count(other), 1)

    def test_copy_local_database(self):
        path = Path(self.folder.name) / "lokal.db"
        old = sqlite3.connect(path)
        old.executescript((Path(__file__).parent / "schema_v3.sql").read_text(encoding="utf-8"))
        old.execute("INSERT INTO users (id, username, full_name, password_hash, role_id) VALUES (7, 'lama', 'Lama', ?, 1)",
                    (accounts.hash_password(test_core.PASSWORD),))
        old.executescript("""INSERT INTO projects (id, name, code, pic_id) VALUES (4, 'Satu', 'SATU', 7);
                             INSERT INTO project_members VALUES (4, 7);
                             INSERT INTO tasks (id, project_id, assignee_id, title, created_by) VALUES (9, 4, 7, 'Lama', 7);
                             INSERT INTO task_requests (project_id, requested_by, title, status, decided_by, task_id)
                                    VALUES (4, 7, 'Lama', 'approved', 7, 9);
                             PRAGMA user_version = 3;""")
        old.close()
        before = path.read_bytes()
        with self.assertRaisesRegex(AgendaError, "sudah berisi akun"):
            copy_to_turso.copy(path, self.con)
        wipe()
        con = db.connect_turso(URL, "test")
        self.assertEqual(copy_to_turso.copy(path, con)["tasks"], 1)
        self.assertEqual(accounts.login(con, "lama", test_core.PASSWORD), 7)
        self.assertEqual([t["id"] for t in tasks.list_tasks(con, 7)], [9])
        self.assertGreater(projects.create_project(con, 7, "Baru", None), 4)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in path.parent.iterdir() if p.name.startswith("lokal")), ["lokal.db"])

    def test_copy_lists_every_table(self):
        self.assertEqual(set(copy_to_turso.TABLES), set(self.columns(self.con)))

    def test_failed_change_is_undone(self):
        with self.assertRaises(ZeroDivisionError):
            with db.transaction(self.con):
                self.con.execute("UPDATE projects SET name = 'Rusak' WHERE id = 1")
                1 / 0
        self.assertEqual(self.con.execute("SELECT count(*) FROM projects WHERE name = 'Rusak'").fetchone()[0], 0)


class TursoAddressTest(unittest.TestCase):
    def test_address(self):
        self.assertEqual(turso._origin(" libsql://nama.turso.io "), "https://nama.turso.io")
        for url in ("http://nama.turso.io", "nama.turso.io", ""):  # never send the token unencrypted
            with self.assertRaises(DatabaseUnavailable):
                turso._origin(url)

    def test_server_down(self):
        con = turso.Connection("http://127.0.0.1:9", "test")
        with self.assertRaisesRegex(DatabaseUnavailable, "tidak bisa dihubungi"):
            con.execute("SELECT 1")

    def test_missing_token(self):
        with mock.patch.dict("os.environ", {"TURSO_DATABASE_URL": "libsql://nama.turso.io", "TURSO_AUTH_TOKEN": ""}):
            with self.assertRaisesRegex(DatabaseUnavailable, "TURSO_AUTH_TOKEN"):
                db.connect()


if __name__ == "__main__":
    unittest.main()
