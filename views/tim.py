# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Role tree with search."""
import html

import streamlit as st

from core import db, projects
from views import ui


def branch(title: str, people: list[dict], keyword: str) -> str:
    shown = [p for p in people if keyword in p["name"].lower()] if keyword else people
    if not shown and (keyword or not people):
        return ""
    items = "".join(f"<li>{html.escape(p['name'])} <small>({html.escape(p['role'])})</small></li>" for p in shown)
    return f"<details open><summary><b>{html.escape(title)}</b></summary><ul>{items}</ul></details>"


with db.session() as con:
    tree = projects.role_tree(con, ui.user_id())

st.title("Struktur tim")
keyword = st.text_input("Cari nama").strip().lower()
content = branch("Admin", tree["admins"], keyword)
for project in tree["projects"]:
    pic, team = project["pic"], project["members"]
    inner = branch("Anggota", team, keyword)
    if keyword and not inner and not (pic and keyword in pic["name"].lower()):
        continue
    label = f"{project['name']} - PIC: {pic['name'] if pic else 'belum ditentukan'}"
    content += f"<details open><summary><b>{html.escape(label)}</b></summary><div style='margin-left:24px'>{inner}</div></details>"
content += branch("Belum masuk proyek", tree["others"], keyword)
if content:
    st.html(content)
else:
    st.info("Nama tidak ditemukan.")
