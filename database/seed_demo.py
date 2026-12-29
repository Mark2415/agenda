# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Fill an empty database with fake people and tasks. Run: python -m database.seed_demo"""
import secrets
import sys
from datetime import timedelta

from core import accounts, clock, db, projects, tasks


def main() -> None:
    with db.session() as con:
        if accounts.has_users(con):
            sys.exit(f"Dibatalkan: {db.db_path()} sudah berisi akun. Data contoh hanya untuk database kosong.")
        password = secrets.token_urlsafe(9)
        admin = accounts.create_first_admin(con, "admin", "Admin Contoh", password)
        pic = accounts.create_user(con, admin, "pic", "Budi Contoh", password, 2)
        staff = [accounts.create_user(con, admin, f"staff{i}", name, password, 3)
                 for i, name in enumerate(("Ani Contoh", "Citra Contoh"), 1)]
        project = projects.create_project(con, admin, "Proyek Contoh", pic)
        projects.set_members(con, admin, project, staff)
        today = clock.today()
        first = tasks.create_task(con, pic, project, "Siapkan laporan bulanan", "Data contoh.", staff[0], 1, today)
        tasks.create_task(con, pic, project, "Rapikan arsip", "", staff[0], 3, None)
        tasks.create_task(con, pic, project, "Hubungi vendor", "", staff[1], 2, today + timedelta(days=3))
        tasks.change_status(con, staff[0], first, "in_progress")
        tasks.request_task(con, staff[1], project, "Usul: buat template surat", "Data contoh.", 2, today + timedelta(days=7))
        accounts.request_account(con, pic, project, "dewi", "Dewi Contoh")
    print(f"Database: {db.db_path()}")
    print("Username: admin, pic, staff1, staff2")
    print(f"Password semua akun contoh: {password}")


if __name__ == "__main__":
    main()
