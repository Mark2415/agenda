# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Admin / PIC: decide proposals, add and edit tasks, set the default project look."""
from datetime import date

import streamlit as st

from core import clock, colors, db, projects, tasks
from views import ui


def task_fields(people: dict, key: str, assignee=None, priority: int = 2, due: date | None = None):
    left, middle, right = st.columns(3)
    options = [None, *people]
    # A disabled assignee is no longer an option, but must not be replaced silently.
    if assignee not in options:
        options.append(assignee)
    chosen = left.selectbox("Penerima", options, index=options.index(assignee), key=f"{key}a",
                            format_func=lambda i: people.get(i, "Akun nonaktif") if i else "Belum ditentukan")
    level = middle.selectbox("Prioritas", list(tasks.PRIORITIES), index=priority - 1,
                             format_func=tasks.PRIORITIES.get, key=f"{key}p")
    earliest = min(due, clock.today()) if due else clock.today()
    deadline = right.date_input("Tenggat (boleh kosong)", due, min_value=earliest, format="DD/MM/YYYY", key=f"{key}d")
    return chosen, level, deadline


def as_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def names(con, uid: int, project_id: int) -> dict:
    return {m["id"]: m["full_name"] for m in projects.members(con, uid, project_id)}


with db.session() as con:
    uid = ui.user_id()
    st.title("Kelola tugas")
    managed = {p["id"]: p["name"] for p in projects.managed_projects(con, uid)}
    if not managed:
        st.info("Belum ada proyek yang kamu pegang.")
        st.stop()
    waiting = tasks.pending_task_requests(con, uid)
    requests, add, edit, look = st.tabs([f"Pengajuan ({len(waiting)})", "Tambah tugas", "Ubah tugas", "Warna dan kode proyek"])

    with requests:
        if not waiting:
            st.info("Tidak ada pengajuan yang menunggu.")
        for r in waiting:
            with st.container(border=True):
                st.markdown(f"**{ui.plain(r['title'])}**")
                st.caption(f"{ui.plain(r['project'])} | diajukan {ui.plain(r['requester'])}, {clock.to_wib(r['created_at'])}")
                if r["description"]:
                    st.text(r["description"])
                people = names(con, uid, r["project_id"])
                with st.form(f"request{r['id']}", border=False):
                    # A deadline that passed while waiting would be refused, so ask for a new one.
                    due = as_date(r["due_date"])
                    due = due if due and due >= clock.today() else None
                    assignee = r["requested_by"] if r["requested_by"] in people else None
                    chosen, priority, deadline = task_fields(people, f"r{r['id']}", assignee, r["priority"], due)
                    reason = st.text_input("Alasan (wajib bila ditolak)")
                    accept, refuse, _ = st.columns([1, 1, 4])
                    if accept.form_submit_button("Acc", type="primary", width="stretch"):
                        ui.run(lambda: tasks.approve_task_request(con, uid, r["id"], chosen, priority, deadline), "Tugas dibuat.")
                    if refuse.form_submit_button("Tolak", width="stretch"):
                        ui.run(lambda: tasks.reject_task_request(con, uid, r["id"], reason), "Pengajuan ditolak.")

    with add:
        project = st.selectbox("Proyek", list(managed), format_func=managed.get)
        people = names(con, uid, project)
        if not people:
            st.warning("Proyek ini belum punya anggota, jadi tugas belum bisa diberi penerima.")
        with st.form("add"):
            title = st.text_input("Judul", max_chars=200)
            description = st.text_area("Deskripsi", max_chars=5000)
            chosen, priority, deadline = task_fields(people, f"n{project}")
            if st.form_submit_button("Tambah", type="primary"):
                ui.run(lambda: tasks.create_task(con, uid, project, title, description, chosen, priority, deadline),
                       "Tugas ditambah.")

    with edit:
        editable = {t["id"]: t for t in tasks.list_tasks(con, uid) if t["project_id"] in managed}
        if not editable:
            st.info("Belum ada tugas.")
        else:
            task_id = st.selectbox("Tugas", list(editable),
                                   format_func=lambda i: f"{editable[i]['title']} ({editable[i]['project']})")
            task = editable[task_id]
            with st.form(f"edit{task_id}"):
                title = st.text_input("Judul", task["title"], max_chars=200)
                description = st.text_area("Deskripsi", task["description"], max_chars=5000)
                chosen, priority, deadline = task_fields(names(con, uid, task["project_id"]), f"e{task_id}",
                                                         task["assignee_id"], task["priority"], as_date(task["due_date"]))
                if st.form_submit_button("Simpan", type="primary"):
                    ui.run(lambda: tasks.update_task(con, uid, task_id, title, description, chosen, priority, deadline),
                           "Tugas disimpan.")
            with st.popover("Hapus tugas", icon=":material/delete:", key=f"delete{task_id}"):
                st.markdown(f"Hapus **{ui.plain(task['title'])}**? Tidak bisa dikembalikan.")
                if st.button("Ya, hapus", type="primary", key=f"confirm{task_id}"):
                    ui.run(lambda: tasks.delete_task(con, uid, task_id), "Tugas dihapus.")

    with look:
        chosen_project = st.selectbox("Proyek", list(managed), format_func=managed.get, key="look")
        style = projects.styles(con, uid)[chosen_project]
        left, right = st.columns(2)
        code = left.text_input("Kode huruf", style["default_code"], max_chars=6, key=f"code{chosen_project}")
        color = right.color_picker("Warna", style["default_color"], key=f"color{chosen_project}")
        st.html(ui.project_bar({"name": style["name"], "code": code.upper(), "color": color,
                                "text_color": colors.readable_on(color)}))
        if st.button("Simpan default", type="primary"):
            ui.run(lambda: projects.set_default_style(con, uid, chosen_project, code, color), "Default proyek disimpan.")
