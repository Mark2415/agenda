# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Aplikasi Agenda. Run: streamlit run app.py"""
import hmac
from contextlib import suppress

import streamlit as st

from core import accounts, clock, db
from core.access import get_actor
from core.errors import AgendaError, DatabaseUnavailable, PermissionDenied
from views import notify, ui

st.set_page_config(page_title="Agenda", page_icon=":material/event_note:", layout="wide")


def first_admin_form(con) -> None:
    st.title("Buat Admin pertama")
    # Online, any visitor can reach this page, so it needs a code only the owner knows.
    local = st.get_option("server.address") == "localhost"
    expected = db.setting("AGENDA_SETUP_CODE")
    if not local and not expected:
        st.error("Isi AGENDA_SETUP_CODE dulu: di Secrets (Streamlit Cloud) atau .env (komputer sendiri).")
        return
    with st.form("first_admin"):
        code = "" if local else st.text_input("Kode setup", type="password")
        username = st.text_input("Username")
        full_name = st.text_input("Nama lengkap")
        password = st.text_input("Password", type="password")
        repeat = st.text_input("Ulangi password", type="password")
        if st.form_submit_button("Buat Admin", type="primary"):
            if not local and not hmac.compare_digest(code.encode(), expected.encode()):
                st.error("Kode setup salah.")
            elif password != repeat:
                st.error("Password tidak sama.")
            else:
                ui.run(lambda: accounts.create_first_admin(con, username, full_name, password), "Admin dibuat. Silakan login.")


def login_form(con) -> None:
    st.title("Agenda")
    with st.form("login"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Login", type="primary"):
            try:
                st.session_state.user_id = accounts.login(con, username, password)
            except AgendaError as e:
                st.error(str(e))
            else:
                st.rerun()


@st.fragment(run_every=60)
def heartbeat(user_id: int) -> None:
    with suppress(DatabaseUnavailable), db.session() as con:  # tries again by itself
        accounts.touch(con, user_id)


@st.fragment(run_every=60)
def lock_notices(user_id: int) -> None:
    """On every page of an Admin; refreshes by itself, so a new lock shows without a click."""
    with suppress(DatabaseUnavailable), db.session() as con:
        for lock in accounts.lock_notices(con, user_id):
            with st.container(border=True, horizontal=True, vertical_alignment="center", key=f"lock{lock['id']}"):
                state = f"terkunci sampai {clock.to_wib(lock['locked_until'])} WIB" if lock["locked"] else "sudah terbuka lagi"
                times = f", {lock['times']} kali terkunci" if lock["times"] > 1 else ""
                st.markdown(f":material/lock: **{ui.plain(lock['full_name'])}** ({ui.plain(lock['username'])}) salah password "
                            f"{accounts.MAX_FAILED_LOGINS} kali pada {clock.to_wib(lock['last'])} WIB{times}. Akun {state}.")
                if lock["locked"] and st.button("Buka kunci", key=f"unlock{lock['id']}", type="primary"):
                    ui.run(lambda: accounts.unlock(con, user_id, lock["id"]), "Kunci dibuka.")
                if st.button("Tutup", key=f"close{lock['id']}"):
                    ui.run(lambda: accounts.close_lock_notice(con, user_id, lock["id"]), "Pemberitahuan ditutup.")


def main() -> None:
    with db.session() as con:
        user_id = st.session_state.get("user_id")
        actor = None
        if user_id is not None:
            try:
                actor = get_actor(con, user_id)
            except PermissionDenied as e:
                st.session_state.clear()
                st.error(str(e))
        ui.apply_theme(actor)
        ui.show_flash()
        if actor is None:
            _, middle, _ = st.columns([1, 2, 1])
            with middle:
                login_form(con) if accounts.has_users(con) else first_admin_form(con)
            return

    allowed = actor.permissions
    manages_accounts = bool(allowed & {"user.manage", "request.approve"})
    pages = [
        ("tugas", "Tugas", "checklist", True),
        ("ajukan_tugas", "Ajukan tugas", "add_task", "task.request" in allowed),
        ("kelola_tugas", "Kelola tugas", "edit_calendar", "task.manage" in allowed),
        ("laporan", "Laporan", "bar_chart", "report.view" in allowed),
        ("akun", "Ajukan akun", "person_add", "request.create" in allowed and not manages_accounts),
        ("proyek", "Proyek", "folder", bool(allowed & {"project.manage", "task.manage"})),
        ("tim", "Struktur tim", "account_tree", True),
        ("pengaturan", "Pengaturan", "settings", True),
    ]
    admin_pages = [
        ("akun", "Akun", "manage_accounts", manages_accounts),
        ("role", "Role", "shield_person", "role.manage" in allowed),
        ("status_online", "Status online", "wifi", "presence.view" in allowed),
        ("log", "Log", "history", "user.manage" in allowed),
    ]
    menu = {title: [st.Page(f"views/{file}.py", title=name, icon=f":material/{icon}:") for file, name, icon, show in group if show]
            for title, group in (("", pages), ("Kontrol admin", admin_pages))}
    navigation = st.navigation({title: group for title, group in menu.items() if group}, position="top")
    with st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center"):
        st.markdown(f"**{ui.plain(actor.full_name)}** ({ui.plain(actor.role)})", width="content")
        if st.button("Logout", icon=":material/logout:"):
            st.session_state.clear()
            st.rerun()
    heartbeat(actor.id)
    with st.container(key="notify"):
        notify.watch(actor.id)
    if "user.manage" in allowed:
        lock_notices(actor.id)
    try:
        navigation.run()
    except (PermissionDenied, DatabaseUnavailable) as e:
        st.error(str(e))


try:
    main()
except DatabaseUnavailable as e:
    st.error(str(e))
