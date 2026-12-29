# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Staff propose a task; it becomes real only after approval."""
import streamlit as st

from core import clock, db, projects, tasks
from views import ui

LABELS = {"pending": "Menunggu", "approved": "Di-acc", "rejected": "Ditolak"}

with db.session() as con:
    uid = ui.user_id()
    st.title("Ajukan tugas")
    joined = {p["id"]: p["name"] for p in projects.joined_projects(con, uid)}
    if not joined:
        st.info("Kamu belum menjadi anggota proyek mana pun.")
    else:
        with st.form("request"):
            project = st.selectbox("Proyek", list(joined), format_func=joined.get)
            title = st.text_input("Judul", max_chars=200)
            description = st.text_area("Deskripsi", max_chars=5000)
            left, right = st.columns(2)
            priority = left.selectbox("Prioritas", list(tasks.PRIORITIES), index=1, format_func=tasks.PRIORITIES.get)
            due = right.date_input("Tenggat (boleh kosong)", None, min_value=clock.today(), format="DD/MM/YYYY")
            if st.form_submit_button("Ajukan", type="primary"):
                ui.run(lambda: tasks.request_task(con, uid, project, title, description, priority, due),
                       "Pengajuan terkirim ke Admin / PIC.")

    st.subheader("Pengajuan saya")
    mine = tasks.my_task_requests(con, uid)
    if mine:
        ui.table([{"Judul": r["title"], "Proyek": r["project"], "Status": LABELS[r["status"]],
                       "Alasan": r["reason"] or "", "Diajukan": clock.to_wib(r["created_at"])} for r in mine])
    else:
        st.caption("Belum ada pengajuan.")
