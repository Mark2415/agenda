# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Admin: create projects, choose the PIC and members."""
import streamlit as st

from core import db, projects
from views import ui

with db.session() as con:
    uid = ui.user_id()
    st.title("Proyek")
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
