# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""PIC request accounts; Admin decides, creates and changes them."""
import streamlit as st

from core import accounts, clock, db, projects
from core.access import get_actor
from views import ui

LABELS = {"pending": "Menunggu", "approved": "Di-acc", "rejected": "Ditolak"}


def show_requests(con, uid: int, can_approve: bool) -> None:
    rows = accounts.list_account_requests(con, uid)
    for r in rows if can_approve else []:
        if r["status"] != "pending":
            continue
        with st.form(f"account{r['id']}"):
            st.markdown(f"**{ui.plain(r['full_name'])}** untuk proyek {ui.plain(r['project'])}, diajukan {ui.plain(r['requester'])}")
            left, right = st.columns(2)
            username = left.text_input("Username", r["username"])
            password = right.text_input("Password sementara", type="password")
            reason = st.text_input("Alasan (wajib bila ditolak)")
            accept, refuse, _ = st.columns([1, 1, 4])
            if accept.form_submit_button("Acc", type="primary", width="stretch"):
                ui.run(lambda: accounts.approve_account(con, uid, r["id"], username, password), "Akun dibuat.")
            if refuse.form_submit_button("Tolak", width="stretch"):
                ui.run(lambda: accounts.reject_account(con, uid, r["id"], reason), "Permohonan ditolak.")
    if rows:
        ui.table([{"Nama": r["full_name"], "Username": r["username"], "Proyek": r["project"], "Pengaju": r["requester"],
                       "Status": LABELS[r["status"]], "Alasan": r["reason"] or "", "Diajukan": clock.to_wib(r["created_at"])}
                      for r in rows])
    else:
        st.info("Belum ada permohonan.")


def request_form(con, uid: int) -> None:
    managed = {p["id"]: p["name"] for p in projects.managed_projects(con, uid)}
    if not managed:
        st.info("Belum ada proyek yang kamu pegang.")
        return
    with st.form("request_account"):
        project = st.selectbox("Proyek", list(managed), format_func=managed.get)
        full_name = st.text_input("Nama lengkap", max_chars=100)
        username = st.text_input("Username", max_chars=32)
        if st.form_submit_button("Ajukan", type="primary"):
            ui.run(lambda: accounts.request_account(con, uid, project, username, full_name), "Permohonan terkirim ke Admin.")


def create_form(con, uid: int, roles: dict) -> None:
    with st.form("create_user"):
        full_name = st.text_input("Nama lengkap", max_chars=100)
        username = st.text_input("Username", max_chars=32)
        password = st.text_input("Password sementara", type="password")
        role = st.selectbox("Role", list(roles), index=list(roles).index(accounts.STAFF_ROLE_ID), format_func=roles.get)
        if st.form_submit_button("Buat akun", type="primary"):
            ui.run(lambda: accounts.create_user(con, uid, username, full_name, password, role), "Akun dibuat.")


def edit_form(con, uid: int, roles: dict) -> None:
    users = {u["id"]: u for u in accounts.list_users(con, uid)}
    target = st.selectbox("Akun", list(users), format_func=lambda i: f"{users[i]['full_name']} ({users[i]['username']})")
    user = users[target]
    with st.form(f"edit{target}"):
        full_name = st.text_input("Nama lengkap", user["full_name"], max_chars=100)
        role = st.selectbox("Role", list(roles), index=list(roles).index(user["role_id"]), format_func=roles.get)
        active = st.checkbox("Aktif (boleh login)", bool(user["is_active"]))
        if st.form_submit_button("Simpan", type="primary"):
            ui.run(lambda: accounts.update_user(con, uid, target, full_name, role, active), "Akun disimpan.")
    with st.form(f"reset{target}", clear_on_submit=True):
        password = st.text_input("Password baru", type="password")
        if st.form_submit_button("Reset password"):
            ui.run(lambda: accounts.reset_password(con, uid, target, password), "Password diganti.")


with db.session() as con:
    uid = ui.user_id()
    allowed = get_actor(con, uid).permissions
    st.title("Akun" if allowed & {"user.manage", "request.approve"} else "Ajukan akun")
    role_names = {r["id"]: r["name"] for r in accounts.list_roles(con)}
    sections = {"Permohonan": lambda: show_requests(con, uid, "request.approve" in allowed)}
    # Whoever may create accounts has no need to ask for one.
    if "request.create" in allowed and "user.manage" not in allowed:
        sections["Ajukan akun"] = lambda: request_form(con, uid)
    if "user.manage" in allowed:
        sections["Buat akun"] = lambda: create_form(con, uid, role_names)
        sections["Ubah akun"] = lambda: edit_form(con, uid, role_names)
    for tab, show in zip(st.tabs(list(sections)), sections.values()):
        with tab:
            show()
