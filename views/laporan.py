# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Progress for the projects the user leads."""
import streamlit as st

from core import db, projects, tasks
from views import ui

with db.session() as con:
    uid = ui.user_id()
    st.title("Laporan progress")
    managed = {p["id"]: p["name"] for p in projects.managed_projects(con, uid)}
    project = st.selectbox("Proyek", [None, *managed], format_func=lambda i: managed.get(i, "Semua proyek saya"))
    rows = tasks.progress(con, uid, project)
    if not rows:
        st.info("Belum ada tugas.")
        st.stop()
    total, done = sum(r["total"] for r in rows), sum(r["done"] for r in rows)
    for column, label, value in zip(st.container(key="metrics").columns(4), ("Total tugas", "Selesai", "Progress", "Terlambat"),
                                    (total, done, f"{tasks.percent(done, total)}%", sum(r["late"] for r in rows))):
        column.metric(label, value)
    ui.table([{"Proyek": r["project"], "Penerima": r["assignee"], "Total": r["total"], "Dikerjakan": r["in_progress"],
                   "Selesai": r["done"], "Terlambat": r["late"], "Progress": f"{r['percent']}%"} for r in rows])
