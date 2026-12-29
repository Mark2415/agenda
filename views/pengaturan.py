# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Theme, default task view, own project look and password."""
import streamlit as st

from core import accounts, colors, db, projects
from core.access import get_actor
from views import notify, ui

VIEWS = {"list": "List", "calendar": "Kalender"}
PARTS = {"page": "Halaman", "menu": "Bar menu", "text": "Tulisan", "table": "Tabel"}
HARMONIES = {"same": "Senada", "near": "Berdekatan", "opposite": "Kontras"}


def fill_scheme() -> None:
    """Runs before the page is drawn again: a picker's value cannot change after it is shown."""
    state = st.session_state
    for part, value in zip(PARTS, colors.scheme(state.base, state.harmony, state.dark == "Gelap")):
        state[f"theme_{part}"] = value


with db.session() as con:
    uid = ui.user_id()
    actor = get_actor(con, uid)
    st.title("Pengaturan")
    st.subheader("Skema warna")
    with st.container(border=True, key="scheme"):
        st.markdown("**Buat skema otomatis**")
        columns = st.columns([1, 2, 2, 2], vertical_alignment="bottom")
        columns[0].color_picker("Warna dasar", "#2563eb", key="base")
        columns[1].selectbox("Gaya", list(HARMONIES), format_func=HARMONIES.get, key="harmony")
        columns[2].selectbox("Mode", ["Terang", "Gelap"], key="dark")
        columns[3].button("Isi otomatis", on_click=fill_scheme, width="stretch")
    for part, value in zip(PARTS, actor.theme):
        st.session_state.setdefault(f"theme_{part}", value)
    theme = tuple(column.color_picker(label, key=f"theme_{part}")
                  for column, (part, label) in zip(st.container(key="theme").columns(4), PARTS.items()))
    view = st.radio("Tampilan tugas awal", accounts.TASK_VIEWS, index=accounts.TASK_VIEWS.index(actor.task_view),
                    format_func=VIEWS.get, horizontal=True)
    if st.button("Simpan tampilan", type="primary"):
        ui.run(lambda: accounts.save_preferences(con, uid, theme, view), "Pengaturan disimpan.")

    st.subheader("Notifikasi browser")
    notify.toggle(uid)

    st.subheader("Tampilan proyek untuk saya")
    styles = projects.styles(con, uid)
    if not styles:
        st.caption("Kamu belum masuk proyek mana pun.")
    else:
        project = st.selectbox("Proyek", list(styles), format_func=lambda i: styles[i]["name"])
        style = styles[project]
        # A new key makes the fields show the saved look again, also when a change was never saved.
        resets = st.session_state.get("style_resets", 0)
        key = f"{resets}-{project}{style['code']}{style['color']}{style['text_color']}"
        columns = st.columns(3)
        code = columns[0].text_input("Kode huruf", style["code"], max_chars=6, key=f"code{key}")
        color = columns[1].color_picker("Warna bar", style["color"], key=f"color{key}")
        text = columns[2].color_picker("Warna tulisan", style["text_color"], key=f"text{key}")
        st.html(ui.project_bar({"name": style["name"], "code": code.upper(), "color": color, "text_color": text}))
        with st.container(horizontal=True):
            if st.button("Simpan untuk saya", type="primary"):
                ui.run(lambda: projects.set_my_style(con, uid, project, code, color, text), "Tampilan proyek disimpan.")
            if st.button("Reset ke setelan PIC", icon=":material/restart_alt:"):
                st.session_state.style_resets = resets + 1
                ui.run(lambda: projects.reset_my_style(con, uid, project), "Kembali ke setelan PIC.")

    st.subheader("Ganti password")
    with st.form("password", clear_on_submit=True):
        current = st.text_input("Password lama", type="password")
        new = st.text_input("Password baru", type="password")
        repeat = st.text_input("Ulangi password baru", type="password")
        if st.form_submit_button("Ganti password"):
            if new != repeat:
                st.error("Password baru tidak sama.")
            else:
                ui.run(lambda: accounts.change_password(con, uid, current, new), "Password diganti.")
