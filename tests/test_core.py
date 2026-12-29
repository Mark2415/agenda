# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Run from the project folder: python -m unittest"""
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from core import access, accounts, clock, colors, db, holidays, logs, notices, projects, tasks
from core.errors import AgendaError, PermissionDenied

PASSWORD = "contoh-password"


class CoreTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "test.db"
        self.con = db.connect(self.path)
        self.admin = accounts.create_first_admin(self.con, "admin", "Admin", PASSWORD)
        self.pic = accounts.create_user(self.con, self.admin, "pic1", "PIC Satu", PASSWORD, 2)
        self.pic2 = accounts.create_user(self.con, self.admin, "pic2", "PIC Dua", PASSWORD, 2)
        self.staff = accounts.create_user(self.con, self.admin, "staff1", "Staff Satu", PASSWORD, 3)
        self.staff2 = accounts.create_user(self.con, self.admin, "staff2", "Staff Dua", PASSWORD, 3)
        self.project = projects.create_project(self.con, self.admin, "Proyek A", self.pic)
        self.other = projects.create_project(self.con, self.admin, "Proyek B", self.pic2)
        projects.set_members(self.con, self.admin, self.project, [self.staff, self.staff2, self.pic2])

    def tearDown(self):
        self.con.close()
        self.folder.cleanup()

    def task(self, title="Tugas", **kw):
        return tasks.create_task(self.con, self.pic, self.project, title, **{"assignee_id": self.staff, **kw})

    def titles(self, user, **kw):
        return [t["title"] for t in tasks.list_tasks(self.con, user, **kw)]

    # login and accounts

    def test_login(self):
        self.assertEqual(accounts.login(self.con, " ADMIN ", PASSWORD), self.admin)
        for username, password in (("admin", "salah-sekali"), ("tidakada", PASSWORD)):
            with self.assertRaisesRegex(AgendaError, "Login gagal"):
                accounts.login(self.con, username, password)
        accounts.update_user(self.con, self.admin, self.staff, "Staff Satu", 3, False)
        with self.assertRaisesRegex(AgendaError, "Login gagal"):
            accounts.login(self.con, "staff1", PASSWORD)

    def fail_login(self, times, username="staff1"):
        for _ in range(times):
            with self.assertRaisesRegex(AgendaError, "Login gagal"):
                accounts.login(self.con, username, "salah-sekali")

    def test_lock_after_three_failures(self):
        self.fail_login(2)
        self.assertEqual(accounts.login(self.con, "staff1", PASSWORD), self.staff)  # success clears the count
        self.fail_login(2)
        self.assertEqual(accounts.lock_notices(self.con, self.admin), [])
        self.fail_login(1)
        with self.assertRaisesRegex(AgendaError, "Login gagal"):
            accounts.login(self.con, "staff1", PASSWORD)
        self.assertEqual(accounts.login(self.con, "staff2", PASSWORD), self.staff2)
        [notice] = accounts.lock_notices(self.con, self.admin)
        self.assertEqual((notice["username"], notice["locked"], notice["times"]), ("staff1", True, 1))
        self.fail_login(5, "tidakada")
        self.assertEqual(len(accounts.lock_notices(self.con, self.admin)), 1)

    def test_lock_ends_after_five_minutes(self):
        self.fail_login(3)
        start = clock.utc_now
        with mock.patch.object(clock, "utc_now", lambda plus=0: start(plus + 4)):
            self.fail_login(3)  # guesses while locked do not make the lock longer
            with self.assertRaises(AgendaError):
                accounts.login(self.con, "staff1", PASSWORD)
        with mock.patch.object(clock, "utc_now", lambda plus=0: start(plus + 6)):
            self.assertFalse(accounts.lock_notices(self.con, self.admin)[0]["locked"])
            self.fail_login(2)  # a full set of tries again
            self.assertEqual(accounts.login(self.con, "staff1", PASSWORD), self.staff)

    def test_only_admin_handles_locks(self):
        self.fail_login(3)
        for action in (accounts.lock_notices, lambda c, u: accounts.unlock(c, u, self.staff),
                       lambda c, u: accounts.close_lock_notice(c, u, self.staff)):
            with self.assertRaises(PermissionDenied):
                action(self.con, self.pic)
        accounts.close_lock_notice(self.con, self.admin, self.staff)
        self.assertEqual(accounts.lock_notices(self.con, self.admin), [])
        with self.assertRaises(AgendaError):
            accounts.login(self.con, "staff1", PASSWORD)  # closing the notice does not unlock
        accounts.unlock(self.con, self.admin, self.staff)
        self.assertEqual(accounts.login(self.con, "staff1", PASSWORD), self.staff)
        self.fail_login(3)
        accounts.reset_password(self.con, self.admin, self.staff, "password-baru")
        self.assertEqual(accounts.login(self.con, "staff1", "password-baru"), self.staff)

    def test_parallel_guesses_cannot_pass_the_limit(self):
        def guess(password):
            with db.session(self.path) as con:
                try:
                    return accounts.login(con, "staff1", password)
                except AgendaError:
                    return None
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(guess, ["salah-sekali"] * 12))
        self.assertIsNone(guess(PASSWORD))
        self.assertEqual(accounts.lock_notices(self.con, self.admin)[0]["times"], 1)

    def test_password_is_stored_hashed(self):
        stored = [r[0] for r in self.con.execute("SELECT password_hash FROM users")]
        self.assertEqual(len(set(stored)), len(stored))
        self.assertFalse(any(PASSWORD in s for s in stored))

    def test_change_password(self):
        with self.assertRaises(AgendaError):
            accounts.change_password(self.con, self.staff, "salah-sekali", "password-baru")
        accounts.change_password(self.con, self.staff, PASSWORD, "password-baru")
        self.assertEqual(accounts.login(self.con, "staff1", "password-baru"), self.staff)

    def test_first_admin_only_once(self):
        with self.assertRaises(AgendaError):
            accounts.create_first_admin(self.con, "admin2", "Admin Dua", PASSWORD)

    def test_only_admin_manages_accounts(self):
        for user in (self.pic, self.staff):
            with self.assertRaises(PermissionDenied):
                accounts.create_user(self.con, user, "baru", "Baru", PASSWORD, 3)
            with self.assertRaises(PermissionDenied):
                accounts.update_user(self.con, user, user, "Naik", 1, True)
            with self.assertRaises(PermissionDenied):
                accounts.reset_password(self.con, user, self.admin, "password-baru")

    def test_last_admin_is_kept(self):
        for role, active in ((3, True), (1, False)):
            with self.assertRaisesRegex(AgendaError, "minimal satu Admin"):
                accounts.update_user(self.con, self.admin, self.admin, "Admin", role, active)
        self.assertEqual(accounts.login(self.con, "admin", PASSWORD), self.admin)

    def test_pic_with_project_cannot_be_demoted(self):
        for role, active in ((3, True), (2, False)):
            with self.assertRaisesRegex(AgendaError, "masih PIC"):
                accounts.update_user(self.con, self.admin, self.pic, "PIC Satu", role, active)

    def test_username_rules(self):
        for bad in ("ab", "ada spasi", "STAFF1", ""):
            with self.assertRaises(AgendaError):
                accounts.create_user(self.con, self.admin, bad, "Nama", PASSWORD, 3)

    def test_account_request_approved(self):
        rid = accounts.request_account(self.con, self.pic, self.project, "baru", "Orang Baru")
        with self.assertRaises(AgendaError):
            accounts.request_account(self.con, self.pic, self.project, "BARU", "Orang Lain")
        with self.assertRaises(PermissionDenied):
            accounts.approve_account(self.con, self.pic, rid, "baru", PASSWORD)
        new = accounts.approve_account(self.con, self.admin, rid, "baru", PASSWORD)
        self.assertIn(new, [m["id"] for m in projects.members(self.con, self.pic, self.project)])
        with self.assertRaisesRegex(AgendaError, "sudah diputuskan"):
            accounts.reject_account(self.con, self.admin, rid, "telat")

    def test_failed_approval_leaves_nothing_behind(self):
        rid = accounts.request_account(self.con, self.pic, self.project, "baru", "Orang Baru")
        accounts.create_user(self.con, self.admin, "baru", "Pemakai Duluan", PASSWORD, 3)
        with self.assertRaisesRegex(AgendaError, "tidak tersedia"):
            accounts.approve_account(self.con, self.admin, rid, "baru", PASSWORD)
        self.assertEqual(accounts.list_account_requests(self.con, self.pic)[0]["status"], "pending")

    def test_account_request_scope(self):
        with self.assertRaises(PermissionDenied):
            accounts.request_account(self.con, self.pic, self.other, "baru", "Orang Baru")
        with self.assertRaises(PermissionDenied):
            accounts.list_account_requests(self.con, self.staff)
        accounts.request_account(self.con, self.pic, self.project, "baru", "Orang Baru")
        self.assertEqual(accounts.list_account_requests(self.con, self.pic2), [])

    def test_custom_role(self):
        role = accounts.create_role(self.con, self.admin, "Pengawas", 2, ["presence.view"])
        user = accounts.create_user(self.con, self.admin, "awas", "Pengawas", PASSWORD, role)
        self.assertEqual(len(accounts.presence(self.con, user)), 6)
        self.assertEqual(self.titles(user), [])
        with self.assertRaises(PermissionDenied):
            projects.create_project(self.con, user, "X", None)
        for level, permissions in ((1, []), (2, ["tidak.ada"])):
            with self.assertRaises(AgendaError):
                accounts.create_role(self.con, self.admin, "Lain", level, permissions)

    def test_online(self):
        now = datetime.now(timezone.utc).replace(microsecond=0)
        ago = lambda s: (now - timedelta(seconds=s)).strftime(clock.DB_FORMAT)
        self.assertTrue(accounts.is_online(ago(119), now))
        self.assertFalse(accounts.is_online(ago(120), now))
        self.assertFalse(accounts.is_online(None, now))
        with self.assertRaises(PermissionDenied):
            accounts.presence(self.con, self.pic)

    def test_preferences(self):
        accounts.save_preferences(self.con, self.staff, colors.DEFAULT_THEME, "calendar")
        self.assertEqual(access.get_actor(self.con, self.staff).task_view, "calendar")
        with self.assertRaises(AgendaError):
            accounts.save_preferences(self.con, self.staff, colors.DEFAULT_THEME, "</style>")

    # browser notices

    def notices(self, user):
        return [(n.title, n.body) for n in notices.current(self.con, user)]

    def test_notices_for_staff(self):
        done = self.task("Selesai")
        for status in ("in_progress", "done"):
            tasks.change_status(self.con, self.staff, done, status)
        self.task("Laporan", due=clock.today())
        self.assertEqual(self.notices(self.staff), [("Tugas baru untukmu", "Laporan (Proyek A)"), ("Tenggat hari ini", "Laporan (Proyek A)")])
        self.assertEqual(self.notices(self.staff2), [])
        self.assertEqual(self.notices(self.pic), [])

    def test_notices_for_proposals(self):
        first = tasks.request_task(self.con, self.staff, self.project, "Usul satu")
        second = tasks.request_task(self.con, self.staff, self.project, "Usul dua")
        for user in (self.pic, self.admin):
            self.assertEqual(self.notices(user)[0], ("Pengajuan tugas masuk", "Usul satu (Proyek A), dari Staff Satu"))
        self.assertEqual(self.notices(self.pic2), [])
        tasks.approve_task_request(self.con, self.pic, first, self.staff, 2, None)
        tasks.reject_task_request(self.con, self.pic, second, "Sudah ada")
        self.assertEqual(self.notices(self.pic), [])
        self.assertEqual(self.notices(self.staff), [("Pengajuan ditolak", "Usul dua. Alasan: Sudah ada"), ("Pengajuan di-acc", "Usul satu")])
        start = clock.utc_now
        with mock.patch.object(clock, "utc_now", lambda plus=0: start(plus + 8 * 24 * 60)):
            self.assertEqual(self.notices(self.staff), [])

    def test_notices_for_admin(self):
        accounts.request_account(self.con, self.pic, self.project, "baru", "Orang Baru")
        self.fail_login(3)
        self.assertEqual([t for t, _ in self.notices(self.admin)], ["Permohonan akun masuk", "Akun terkunci"])
        self.assertEqual(self.notices(self.pic), [])

    # projects

    def test_pic_must_have_right_role(self):
        with self.assertRaises(AgendaError):
            projects.create_project(self.con, self.admin, "Proyek C", self.staff)
        with self.assertRaises(PermissionDenied):
            projects.set_pic(self.con, self.pic, self.project, self.pic2)

    def test_member_with_task_cannot_be_removed(self):
        self.task()
        with self.assertRaisesRegex(AgendaError, "Staff Satu"):
            projects.set_members(self.con, self.admin, self.project, [])
        self.assertEqual(len(projects.members(self.con, self.pic, self.project)), 3)

    def test_request_project(self):
        self.assertEqual([p["name"] for p in projects.requestable_projects(self.con, self.pic2)], ["Proyek A"])
        rid = projects.request_project(self.con, self.pic2, self.project)
        for project in (self.project, self.other):  # already asked, already theirs
            with self.assertRaises(AgendaError):
                projects.request_project(self.con, self.pic2, project)
        for user in (self.staff, self.admin):
            with self.assertRaises(PermissionDenied):
                projects.request_project(self.con, user, self.project)
        with self.assertRaises(PermissionDenied):
            projects.approve_project_request(self.con, self.pic2, rid)
        self.assertEqual(self.notices(self.admin), [("Permintaan proyek masuk", "Proyek A, dari PIC Dua")])
        ask = tasks.request_task(self.con, self.staff, self.project, "Ide")
        with self.assertRaises(PermissionDenied):
            tasks.approve_task_request(self.con, self.pic2, ask, self.staff, 2, None)
        projects.approve_project_request(self.con, self.admin, rid)
        tasks.approve_task_request(self.con, self.pic2, ask, self.staff, 2, None)
        self.assertIn(("Permintaan proyek di-acc", "Proyek A"), self.notices(self.pic2))
        self.assertEqual(projects.managed_projects(self.con, self.pic), [])
        with self.assertRaisesRegex(AgendaError, "sudah diputuskan"):
            projects.approve_project_request(self.con, self.admin, rid)

    def test_request_project_rejected(self):
        rid = projects.request_project(self.con, self.pic2, self.project)
        with self.assertRaises(AgendaError):
            projects.reject_project_request(self.con, self.admin, rid, " ")
        projects.reject_project_request(self.con, self.admin, rid, "Sudah ada PIC")
        self.assertEqual(self.notices(self.pic2), [("Permintaan proyek ditolak", "Proyek A. Alasan: Sudah ada PIC")])
        rid = projects.request_project(self.con, self.pic2, self.project)
        accounts.update_user(self.con, self.admin, self.pic2, "PIC Dua", 2, True)
        projects.set_pic(self.con, self.admin, self.other, None)
        accounts.update_user(self.con, self.admin, self.pic2, "PIC Dua", 3, True)
        with self.assertRaisesRegex(AgendaError, "PIC harus"):
            projects.approve_project_request(self.con, self.admin, rid)

    def test_delete_project(self):
        rid = tasks.request_task(self.con, self.staff, self.project, "Ide")
        tasks.set_pin(self.con, self.staff, tasks.approve_task_request(self.con, self.pic, rid, self.staff, 1, None), True)
        accounts.request_account(self.con, self.pic, self.project, "baru", "Orang Baru")
        projects.set_my_style(self.con, self.staff, self.project, "X", "#ffffff", "#000000")
        projects.set_members(self.con, self.admin, self.other, [self.staff])
        kept = tasks.create_task(self.con, self.pic2, self.other, "Tetap", assignee_id=self.staff)
        with self.assertRaises(PermissionDenied):
            projects.delete_project(self.con, self.pic, self.project)
        self.assertEqual(projects.contents(self.con, self.admin, self.project),
                         {"task_requests": 1, "tasks": 1, "account_requests": 1})
        projects.delete_project(self.con, self.admin, self.project)
        self.assertEqual([p["id"] for p in projects.managed_projects(self.con, self.admin)], [self.other])
        self.assertEqual([t["id"] for t in tasks.list_tasks(self.con, self.admin)], [kept])
        self.assertEqual(self.con.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(accounts.login(self.con, "staff1", PASSWORD), self.staff)
        with self.assertRaisesRegex(AgendaError, "tidak ditemukan"):
            projects.delete_project(self.con, self.admin, self.project)

    def test_role_tree(self):
        tree = projects.role_tree(self.con, self.staff)
        self.assertEqual([p["name"] for p in tree["admins"]], ["Admin"])
        self.assertEqual(tree["projects"][0]["pic"]["name"], "PIC Satu")
        self.assertEqual(len(tree["projects"][0]["members"]), 3)
        self.assertEqual(tree["others"], [])

    # colours

    def test_theme(self):
        theme = lambda: access.get_actor(self.con, self.staff).theme
        self.assertEqual(theme(), colors.DEFAULT_THEME)
        self.con.execute("UPDATE users SET theme = 'sand' WHERE id = ?", (self.staff,))  # a removed preset
        self.assertEqual(theme(), colors.DEFAULT_THEME)
        accounts.save_preferences(self.con, self.staff, ("#101820", "#FF0000", "#ffffff", "#ABCDEF"), "list")
        self.assertEqual(theme(), ("#101820", "#ff0000", "#ffffff", "#abcdef"))
        for bad in (("#fff", "#ff0000", "#000000", "#ffffff"), ("#ffffff", "#ff0000", "#000000", "red;}</style>"),
                    ("#ffffff", "#ff0000", "#fefefe", "#ffffff")):
            with self.assertRaises(AgendaError):
                accounts.save_preferences(self.con, self.staff, bad, "list")

    def test_contrast(self):
        self.assertAlmostEqual(colors.contrast("#000000", "#ffffff"), 21)
        self.assertEqual(colors.readable_on("#fde68a"), "#111827")
        self.assertEqual(colors.readable_on("#1e3a8a"), "#ffffff")

    def test_scheme_is_always_readable(self):
        self.assertEqual(colors.scheme("#2563EB", "same", False)[1], "#2563eb")
        steps = ("00", "55", "aa", "ff")
        for base in (f"#{r}{g}{b}" for r in steps for g in steps for b in steps):
            for harmony in colors.HARMONIES:
                for dark in (False, True):
                    page, _, text, table = map(colors.color, colors.scheme(base, harmony, dark))
                    self.assertGreater(colors.contrast(text, page), 7)
                    self.assertGreater(colors.contrast(colors.readable_on(table), table), 7)

    def test_project_codes_are_unique(self):
        ids = [projects.create_project(self.con, self.admin, name, None) for name in ("Pasar Agung", "PA", "!!!", "Gudang")]
        style = projects.styles(self.con, self.admin)
        self.assertEqual([style[i]["code"] for i in ids], ["PA2", "PA3", "P", "GUD"])

    def test_default_style_set_by_pic(self):
        projects.set_default_style(self.con, self.pic, self.project, "abc", "#AA0000")
        seen = projects.styles(self.con, self.staff)[self.project]
        self.assertEqual((seen["code"], seen["color"], seen["text_color"]), ("ABC", "#aa0000", "#ffffff"))
        for user in (self.staff, self.pic2):
            with self.assertRaises(PermissionDenied):
                projects.set_default_style(self.con, user, self.project, "X", "#000000")
        with self.assertRaisesRegex(AgendaError, "proyek lain"):
            projects.set_default_style(self.con, self.admin, self.other, "abc", "#000000")
        for code, color in (("TERLALU", "#000000"), ("A B", "#000000"), ("A", "merah")):
            with self.assertRaises(AgendaError):
                projects.set_default_style(self.con, self.pic, self.project, code, color)

    def test_own_style_is_personal(self):
        look = lambda user: tuple(projects.styles(self.con, user)[self.project][k] for k in ("code", "color", "text_color"))
        projects.set_default_style(self.con, self.pic, self.project, "ABC", "#aa0000")
        projects.set_my_style(self.con, self.staff, self.project, "ABC", "#ffff00", "#0000ff")
        self.assertEqual(look(self.staff), ("ABC", "#ffff00", "#0000ff"))
        self.assertEqual(look(self.staff2), ("ABC", "#aa0000", "#ffffff"))
        projects.set_default_style(self.con, self.pic, self.project, "NEW", "#00aa00")
        self.assertEqual(look(self.staff), ("NEW", "#ffff00", "#0000ff"))
        with self.assertRaisesRegex(AgendaError, "sulit dibaca"):
            projects.set_my_style(self.con, self.staff, self.project, "ABC", "#ffff00", "#ffffff")
        projects.reset_my_style(self.con, self.staff, self.project)
        self.assertEqual(look(self.staff), look(self.staff2))
        with self.assertRaises(PermissionDenied):
            projects.set_my_style(self.con, self.staff, self.other, "X", "#ffff00", "#000000")

    # tasks

    def test_task_visibility(self):
        self.task("Punya satu")
        self.task("Punya dua", assignee_id=self.staff2)
        self.assertEqual(self.titles(self.staff), ["Punya satu"])
        self.assertEqual(len(self.titles(self.pic)), 2)
        self.assertEqual(len(self.titles(self.admin)), 2)
        self.assertEqual(self.titles(self.pic2), [])

    def test_pic_cannot_manage_project_they_only_joined(self):
        with self.assertRaises(PermissionDenied):
            tasks.create_task(self.con, self.pic2, self.project, "X")
        with self.assertRaises(PermissionDenied):
            tasks.progress(self.con, self.pic2, self.project)
        self.assertEqual([p["id"] for p in projects.managed_projects(self.con, self.pic2)], [self.other])

    def test_task_validation(self):
        outsider = accounts.create_user(self.con, self.admin, "luar", "Orang Luar", PASSWORD, 3)
        for bad in ({"title": " "}, {"assignee_id": outsider}, {"priority": 9}, {"due": clock.today() - timedelta(days=1)}):
            with self.assertRaises(AgendaError):
                self.task(**bad)
        with self.assertRaises(PermissionDenied):
            tasks.create_task(self.con, self.staff, self.project, "X")

    def test_search_and_sort(self):
        day = clock.today()
        self.task("Bayar A", priority=3)
        self.task("Lapor", priority=1, due=day + timedelta(days=9))
        last = self.task("bayar B", priority=2, due=day)
        self.assertEqual(self.titles(self.staff), ["bayar B", "Lapor", "Bayar A"])
        self.assertEqual(self.titles(self.staff, sort="priority"), ["Lapor", "bayar B", "Bayar A"])
        self.assertEqual(self.titles(self.staff, keyword="BAYAR"), ["bayar B", "Bayar A"])
        self.assertEqual(self.titles(self.staff, keyword="100%"), [])
        tasks.change_status(self.con, self.staff, last, "in_progress")
        self.assertEqual(self.titles(self.staff, status="in_progress"), ["bayar B"])

    def test_filter_and_sort_by_project(self):
        projects.set_members(self.con, self.admin, self.other, [self.staff])
        tasks.create_task(self.con, self.pic2, self.other, "Di B", assignee_id=self.staff, due=clock.today())
        self.task("Di A")
        self.assertEqual(self.titles(self.staff), ["Di B", "Di A"])
        self.assertEqual(self.titles(self.staff, sort="project"), ["Di A", "Di B"])
        self.assertEqual(self.titles(self.staff, project_id=self.other), ["Di B"])
        self.assertEqual(self.titles(self.pic, project_id=self.other), [])

    def test_pin_is_personal(self):
        self.task("Satu", due=clock.today())
        second = self.task("Dua")
        tasks.set_pin(self.con, self.staff, second, True)
        tasks.set_pin(self.con, self.staff, second, True)
        self.assertEqual(self.titles(self.staff), ["Dua", "Satu"])
        self.assertEqual(self.titles(self.pic), ["Satu", "Dua"])
        tasks.set_pin(self.con, self.staff, second, False)
        self.assertEqual(self.titles(self.staff), ["Satu", "Dua"])
        with self.assertRaises(PermissionDenied):
            tasks.set_pin(self.con, self.staff2, second, True)

    def test_status_flow(self):
        tid = self.task()
        with self.assertRaises(AgendaError):
            tasks.change_status(self.con, self.staff, tid, "done")
        with self.assertRaises(PermissionDenied):
            tasks.change_status(self.con, self.staff2, tid, "in_progress")
        for status in ("in_progress", "done", "in_progress"):
            tasks.change_status(self.con, self.staff, tid, status)

    def test_overdue_task_stays_editable(self):
        tid = self.task()
        past = clock.today() - timedelta(days=3)
        self.con.execute("UPDATE tasks SET due_date = ? WHERE id = ?", (past.isoformat(), tid))
        tasks.update_task(self.con, self.pic, tid, "Judul baru", "", self.staff, 1, past)
        with self.assertRaises(AgendaError):
            tasks.update_task(self.con, self.pic, tid, "Judul", "", self.staff, 1, past - timedelta(days=1))
        with self.assertRaises(PermissionDenied):
            tasks.update_task(self.con, self.staff, tid, "Judul", "", self.staff, 1, past)

    def test_delete_task(self):
        rid = tasks.request_task(self.con, self.staff, self.project, "Ide")
        tid = tasks.approve_task_request(self.con, self.pic, rid, self.staff, 1, None)
        tasks.set_pin(self.con, self.staff, tid, True)
        for user in (self.staff, self.pic2):
            with self.assertRaises(PermissionDenied):
                tasks.delete_task(self.con, user, tid)
        self.assertEqual(self.titles(self.staff), ["Ide"])
        tasks.delete_task(self.con, self.pic, tid)
        self.assertEqual(self.titles(self.admin), [])
        self.assertEqual(self.con.execute("SELECT count(*) FROM task_pins").fetchone()[0], 0)
        request = tasks.my_task_requests(self.con, self.staff)[0]
        self.assertEqual((request["status"], request["task_id"]), ("approved", None))
        with self.assertRaisesRegex(AgendaError, "tidak ditemukan"):
            tasks.delete_task(self.con, self.pic, tid)

    # activity log

    def actions(self):
        return [e["action"] for entries in logs.by_hour(self.con, self.admin).values() for e in entries]

    def test_log_records_changes(self):
        tid = self.task("Surat")
        tasks.change_status(self.con, self.staff, tid, "in_progress")
        tasks.delete_task(self.con, self.admin, tid)
        self.assertEqual(self.actions()[:3], ["Hapus tugas: Surat (Proyek A)", "Status Dikerjakan: Surat (Proyek A)",
                                              "Tambah tugas: Surat (Proyek A)"])
        self.assertNotIn(PASSWORD, " ".join(self.actions()))
        before = self.actions()
        with self.assertRaises(PermissionDenied):
            tasks.create_task(self.con, self.staff, self.project, "Tidak boleh")
        self.assertEqual(self.actions(), before)

    def test_log_only_for_admin(self):
        for user in (self.pic, self.staff):
            with self.assertRaises(PermissionDenied):
                logs.by_hour(self.con, user)

    def test_log_by_hour_and_deleted_after_a_day(self):
        self.con.execute("DELETE FROM activity_logs")
        now = datetime(2026, 12, 29, 6, 30, tzinfo=timezone.utc)
        for minutes, action in ((24 * 60, "sehari"), (24 * 60 - 1, "hampir"), (31, "jam lalu"), (5, "baru"), (0, "kini")):
            self.con.execute("INSERT INTO activity_logs (user_id, action, created_at) VALUES (?, ?, ?)",
                             (self.admin, action, (now - timedelta(minutes=minutes)).strftime(clock.DB_FORMAT)))
        at = lambda plus=0: (now + timedelta(minutes=plus)).strftime(clock.DB_FORMAT)
        with mock.patch.object(clock, "utc_now", at):
            hours = logs.by_hour(self.con, self.admin)
        self.assertEqual({h: [e["action"] for e in v] for h, v in hours.items()},
                         {"29-12-2026 13:00": ["kini", "baru"], "29-12-2026 12:00": ["jam lalu"], "28-12-2026 13:00": ["hampir"]})
        self.assertEqual(self.con.execute("SELECT count(*) FROM activity_logs").fetchone()[0], 4)

    def test_task_request(self):
        rid = tasks.request_task(self.con, self.staff, self.project, "Ide")
        self.assertEqual(self.titles(self.admin), [])
        for user in (self.staff, self.pic2):
            with self.assertRaises(PermissionDenied):
                tasks.approve_task_request(self.con, user, rid, self.staff, 2, None)
        self.assertEqual(tasks.pending_task_requests(self.con, self.pic2), [])
        tid = tasks.approve_task_request(self.con, self.pic, rid, self.staff, 1, None)
        self.assertEqual(self.titles(self.staff), ["Ide"])
        self.assertEqual(tasks.my_task_requests(self.con, self.staff)[0]["task_id"], tid)
        with self.assertRaisesRegex(AgendaError, "sudah diputuskan"):
            tasks.approve_task_request(self.con, self.admin, rid, self.staff, 1, None)

    def test_task_request_rejected(self):
        rid = tasks.request_task(self.con, self.staff, self.project, "Ide")
        with self.assertRaises(AgendaError):
            tasks.reject_task_request(self.con, self.pic, rid, " ")
        tasks.reject_task_request(self.con, self.pic, rid, "Belum perlu")
        self.assertEqual(self.titles(self.admin), [])
        with self.assertRaises(PermissionDenied):
            tasks.request_task(self.con, self.staff, self.other, "Ide")

    def test_progress(self):
        done, late = self.task("A"), self.task("B")
        self.task("C", assignee_id=self.staff2)
        for status in ("in_progress", "done"):
            tasks.change_status(self.con, self.staff, done, status)
        self.con.execute("UPDATE tasks SET due_date = '2020-01-01' WHERE id IN (?, ?)", (done, late))
        row = next(r for r in tasks.progress(self.con, self.pic) if r["assignee"] == "Staff Satu")
        self.assertEqual((row["total"], row["done"], row["late"], row["percent"]), (2, 1, 1, 50))
        self.assertEqual(tasks.progress(self.con, self.pic2), [])
        self.assertIsNone(tasks.percent(0, 0))
        with self.assertRaises(PermissionDenied):
            tasks.progress(self.con, self.staff)

    # holidays

    def test_holidays(self):
        text = "\r\n".join([
            "BEGIN:VCALENDAR", "BEGIN:VEVENT", "DTSTART;VALUE=DATE:20270101", "DTEND;VALUE=DATE:20270103",
            "SUMMARY:Tahun Baru\\, libur pan", " jang", "DESCRIPTION:Hari libur nasional", "END:VEVENT",
            "BEGIN:VEVENT", "DTSTART;VALUE=DATE:20270214", "SUMMARY:Valentine", "DESCRIPTION:Perayaan\\nUntuk menyembunyikan", "END:VEVENT",
            "END:VCALENDAR", ""])
        found = holidays.parse(text)
        self.assertEqual(sorted(found), [date(2027, 1, 1), date(2027, 1, 2), date(2027, 2, 14)])
        self.assertEqual(found[date(2027, 1, 2)], [holidays.Holiday("Tahun Baru, libur panjang", True)])
        self.assertFalse(found[date(2027, 2, 14)][0].day_off)

    def test_holidays_offline(self):
        for reply in (OSError("offline"), ValueError("rusak")):
            with mock.patch("urllib.request.urlopen", side_effect=reply), self.assertRaises(AgendaError):
                holidays.fetch()

    # database

    def test_upgrade_from_version_1(self):
        path = Path(self.folder.name) / "old.db"
        old = sqlite3.connect(path)
        old.executescript((Path(__file__).parent / "schema_v1.sql").read_text(encoding="utf-8"))
        old.executescript("""INSERT INTO users (id, username, full_name, password_hash, role_id) VALUES (1, 'lama', 'Lama', 'x', 1);
                             INSERT INTO projects (name) VALUES ('Satu'), ('Dua');
                             INSERT INTO tasks (project_id, title, created_by) VALUES (1, 'Tugas lama', 1);""")
        old.close()
        for _ in range(2):  # the second open must change nothing
            with db.session(path) as con:
                self.assertEqual(self.columns(con), self.columns(self.con))
                self.assertEqual([s["code"] for s in projects.styles(con, 1).values()], ["P2", "P1"])
                self.assertEqual([t["title"] for t in tasks.list_tasks(con, 1)], ["Tugas lama"])
                self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])
        backup = sqlite3.connect(path.with_name("old.db.v1.bak"))
        self.assertEqual(backup.execute("SELECT count(*) FROM tasks").fetchone()[0], 1)
        backup.close()

    def test_upgrade_from_version_2(self):
        path = Path(self.folder.name) / "v2.db"
        old = sqlite3.connect(path)
        old.executescript((Path(__file__).parent / "schema_v2.sql").read_text(encoding="utf-8"))
        old.execute("INSERT INTO users (id, username, full_name, password_hash, role_id) VALUES (1, 'lama', 'Lama', ?, 1)",
                    (accounts.hash_password(PASSWORD),))
        old.execute("PRAGMA user_version = 2")
        old.commit()
        old.close()
        with db.session(path) as con:
            self.assertEqual(self.columns(con), self.columns(self.con))
            self.assertEqual(accounts.login(con, "lama", PASSWORD), 1)
        self.assertTrue(path.with_name("v2.db.v2.bak").exists())

    def test_upgrade_from_version_3(self):
        path = Path(self.folder.name) / "v3.db"
        old = sqlite3.connect(path)
        old.executescript((Path(__file__).parent / "schema_v3.sql").read_text(encoding="utf-8"))
        old.executescript("""INSERT INTO users (id, username, full_name, password_hash, role_id) VALUES (1, 'lama', 'Lama', 'x', 1);
                             INSERT INTO projects (name, code) VALUES ('Satu', 'SATU');
                             INSERT INTO tasks (project_id, title, created_by) VALUES (1, 'Tugas lama', 1);
                             PRAGMA user_version = 3;""")
        old.close()
        with db.session(path) as con:
            self.assertEqual(self.columns(con), self.columns(self.con))
            self.assertEqual([t["title"] for t in tasks.list_tasks(con, 1)], ["Tugas lama"])
            tasks.delete_task(con, 1, 1)
            self.assertEqual(len(logs.by_hour(con, 1)), 1)
        self.assertTrue(path.with_name("v3.db.v3.bak").exists())

    @staticmethod
    def columns(con):
        names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        return {n: {tuple(r)[1:4] for r in con.execute(f"PRAGMA table_info({n})")} for n in names}

    def test_newer_database_is_refused(self):
        self.con.execute("PRAGMA user_version = 99")
        with self.assertRaises(RuntimeError):
            db.connect(self.path)

    def test_relative_database_path(self):
        with mock.patch.dict("os.environ", {"AGENDA_DB_PATH": "database/agenda.db"}):
            self.assertEqual(db.db_path(), db.ROOT / "database" / "agenda.db")
        with mock.patch.dict("os.environ", {"AGENDA_DB_PATH": str(self.path)}):
            self.assertEqual(db.db_path(), self.path)

    def test_env_file(self):
        env = Path(self.folder.name) / ".env"
        self.assertIsNone(db.setting("AGENDA_TEST", env))
        env.write_text('# AGENDA_TEST=salah\nKOSONG=\nAGENDA_TEST = "C:\\data\\a=b.db"\n', encoding="utf-8-sig")
        self.assertEqual(db.setting("AGENDA_TEST", env), "C:\\data\\a=b.db")
        self.assertIsNone(db.setting("KOSONG", env))
        with mock.patch.dict("os.environ", AGENDA_TEST="dari-sistem"):
            self.assertEqual(db.setting("AGENDA_TEST", env), "dari-sistem")

    def test_reopen_keeps_data(self):
        self.task("Tersimpan")
        self.con.close()
        self.con = db.connect(self.path)
        self.assertEqual(self.titles(self.staff), ["Tersimpan"])


if __name__ == "__main__":
    unittest.main()
