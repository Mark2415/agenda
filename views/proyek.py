# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Admin: create projects, choose the PIC and members, decide requests. PIC: ask to lead a project."""
import streamlit as st

from core import clock, db, projects
from core.access import get_actor
from views import ui

LABELS = {"pending": "Menunggu", "approved": "Di-acc", "rejected": "Ditolak"}


def request_page(con, uid: int) -> None:
    options = {p["id"]: f"{p['name']} (PIC: {p['pic'] or 'belum ada'})" for p in projects.requestable_projects(con, uid)}
    if options:
        with st.form("request_project"):
            project = st.selectbox("Proyek", list(options), format_func=options.get)
            if st.form_submit_button("Minta jadi PIC", type="primary"):
                ui.run(lambda: projects.request_project(con, uid, project), "Permintaan terkirim ke Admin.")
    else:
        st.info("Tidak ada proyek yang bisa diminta.")
    if rows := projects.my_project_requests(con, uid):
        ui.table([{"Proyek": r["project"], "Status": LABELS[r["status"]], "Alasan": r["reason"] or "",
                   "Diminta": clock.to_wib(r["created_at"])} for r in rows])


def decide_requests(con, uid: int) -> None:
    for r in projects.pending_project_requests(con, uid):
        with st.form(f"lead{r['id']}"):
            st.markdown(f"**{ui.plain(r['requester'])}** minta jadi PIC **{ui.plain(r['project'])}**. "
                        f"PIC sekarang: {ui.plain(r['pic'] or 'belum ada')}")
            reason = st.text_input("Alasan (wajib bila ditolak)")
            accept, refuse, _ = st.columns([1, 1, 4])
            if accept.form_submit_button("Acc", type="primary", width="stretch"):
                ui.run(lambda: projects.approve_project_request(con, uid, r["id"]), "PIC diganti.")
            if refuse.form_submit_button("Tolak", width="stretch"):
                ui.run(lambda: projects.reject_project_request(con, uid, r["id"], reason), "Permintaan ditolak.")


with db.session() as con:
    uid = ui.user_id()
    st.title("Proyek")
    if "project.manage" not in get_actor(con, uid).permissions:
        request_page(con, uid)
        st.stop()
    decide_requests(con, uid)
    pics = {u["id"]: u["full_name"] for u in projects.possible_pics(con, uid)}
    people = {u["id"]: f"{u['full_name']} ({u['username']})" for u in projects.active_users(con, uid)}
    everything = {p["id"]: p for p in projects.managed_projects(con, uid)}
    pic_name = lambda i: pics.get(i, "Belum ditentukan")

    with st.expander("Buat proyek", expanded=not everything):
        with st.form("create"):
            name = st.text_input("Nama proyek", max_chars=100)
            pic = st.selectbox("PIC", [None, *pics], format_func=pic_name)
            if st.form_submit_button("Buat", type="primary"):
                ui.run(lambda: projects.create_project(con, uid, name, pic), "Proyek dibuat.")

    if everything:
        project = st.selectbox("Proyek", list(everything), format_func=lambda i: everything[i]["name"])
        current = everything[project]["pic_id"]
        with st.form(f"pic{project}"):
            options = [None, *pics]
            pic = st.selectbox("PIC", options, index=options.index(current) if current in options else 0, format_func=pic_name)
            if st.form_submit_button("Simpan PIC", type="primary"):
                ui.run(lambda: projects.set_pic(con, uid, project, pic), "PIC disimpan.")
        with st.form(f"members{project}"):
            joined = [m["id"] for m in projects.members(con, uid, project)]
            chosen = st.multiselect("Anggota", list(people), joined, format_func=people.get, placeholder="Pilih anggota")
            if st.form_submit_button("Simpan anggota", type="primary"):
                ui.run(lambda: projects.set_members(con, uid, project, chosen), "Anggota disimpan.")
        count = projects.contents(con, uid, project)
        with st.popover("Hapus proyek", icon=":material/delete:", key=f"delete{project}"):
            st.markdown(f"Hapus **{ui.plain(everything[project]['name'])}** beserta {count['tasks']} tugas, "
                        f"{count['task_requests']} pengajuan tugas, dan {count['account_requests']} permohonan akun? "
                        "Tidak bisa dikembalikan.")
            if st.button("Ya, hapus", type="primary", key=f"confirm{project}"):
                ui.run(lambda: projects.delete_project(con, uid, project), "Proyek dihapus.")
