# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Task list or calendar with holidays; search, filter, sort, pin and status changes."""
import calendar
import html
from datetime import date

import streamlit as st

from core import clock, db, holidays, projects, tasks
from core.access import get_actor
from core.errors import AgendaError
from views import ui

PAGE_SIZE = 20
SORT_LABELS = {"due": "Tenggat", "created": "Waktu pemberian", "priority": "Prioritas", "project": "Proyek"}
VIEW_LABELS = {"list": "List", "calendar": "Kalender"}
ACTION_LABELS = {"todo": "Mulai", "in_progress": "Selesaikan", "done": "Buka lagi"}
MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
          "Agustus", "September", "Oktober", "November", "Desember"]


def show_list(con, uid: int, rows: list, styles: dict) -> None:
    pages = max(1, -(-len(rows) // PAGE_SIZE))
    page = st.number_input(f"Halaman (dari {pages})", 1, pages) if pages > 1 else 1
    for task in rows[(page - 1) * PAGE_SIZE: page * PAGE_SIZE]:
        late = task["status"] != "done" and task["due_date"] and task["due_date"] < clock.today().isoformat()
        with st.container(border=True):
            st.html(ui.project_bar(styles[task["project_id"]]))
            info, action = st.columns([5, 1], vertical_alignment="center")
            with info:
                st.markdown(f"**{ui.plain(task['title'])}**" + (" :red-badge[Terlambat]" if late else ""))
                st.caption(" | ".join([
                    ui.plain(task["assignee"] or "Belum ada penerima"),
                    f"Tenggat {date.fromisoformat(task['due_date']):%d-%m-%Y}" if task["due_date"] else "Tanpa tenggat",
                    f"Prioritas {tasks.PRIORITIES[task['priority']].lower()}",
                    tasks.STATUSES[task["status"]],
                ]))
                if task["description"]:
                    with st.expander("Deskripsi"):
                        st.text(task["description"])
            with action:
                following = tasks.NEXT_STATUS[task["status"]]
                if st.button(ACTION_LABELS[task["status"]], key=f"status{task['id']}", width="stretch"):
                    ui.run(lambda: tasks.change_status(con, uid, task["id"], following),
                           f"Status: {tasks.STATUSES[following]}")
                if st.button("Lepas pin" if task["pinned"] else "Pin", key=f"pin{task['id']}", icon=":material/push_pin:",
                             type="primary" if task["pinned"] else "secondary", width="stretch"):
                    ui.run(lambda: tasks.set_pin(con, uid, task["id"], not task["pinned"]),
                           "Pin dilepas" if task["pinned"] else "Tugas di-pin")


def task_chip(task, style: dict) -> str:
    hint = f"{style['name']}: {task['title']} (prioritas {tasks.PRIORITIES[task['priority']].lower()})"
    urgent = "! " if task["priority"] == 1 else ""
    return (f'<div class="t {task["status"]}" title="{html.escape(hint)}" style="background:{style["color"]};'
            f'color:{style["text_color"]}">{urgent}<b>{html.escape(style["code"])}</b> <i>{html.escape(task["title"])}</i></div>')


def move_month(step: int) -> None:
    year, month = st.session_state.month
    index = year * 12 + month - 1 + step
    st.session_state.month = (index // 12, index % 12 + 1)


@st.cache_data(ttl=86400, show_spinner="Mengambil hari libur...")
def daily_holidays() -> dict:
    return holidays.fetch()


@st.cache_data(ttl=300, show_spinner=False)
def holidays_or_none() -> dict | None:
    """Remember a failure for 5 minutes, so being offline does not slow down every click."""
    try:
        return daily_holidays()
    except AgendaError:
        return None


def show_calendar(rows: list, styles: dict) -> None:
    today = clock.today()
    year, month = st.session_state.setdefault("month", (today.year, today.month))
    previous, title, following = st.container(key="month").columns([1, 4, 1], vertical_alignment="center")
    previous.button("Sebelumnya", on_click=move_month, args=(-1,), width="stretch")
    title.subheader(f"{MONTHS[month - 1]} {year}", text_alignment="center")
    following.button("Berikutnya", on_click=move_month, args=(1,), width="stretch")

    days_off = holidays_or_none()
    by_day: dict[str, list] = {}
    for task in rows:
        by_day.setdefault(task["due_date"], []).append(task)
    cells = "".join(f"<th>{d}</th>" for d in ("Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"))
    body, details = f"<tr>{cells}</tr>", ""
    for week in calendar.Calendar().monthdatescalendar(year, month):
        body += "<tr>"
        for day in week:
            special = (days_off or {}).get(day, [])
            items = "".join(
                f'<div class="{"off" if h.day_off else "note"}" title="{html.escape(h.name)}">{html.escape(h.name)}</div>'
                for h in special)
            items += "".join(task_chip(t, styles[t["project_id"]]) for t in by_day.get(day.isoformat(), []))
            css = ("out " if day.month != month else "") + ("today " if day == today else "") + ("red" if any(h.day_off for h in special) else "")
            if items and day.month == month:
                details += f'<div class="day"><b>{day.day}</b><div>{items}</div></div>'
            body += f'<td class="{css}"><span>{day.day}</span>{items}</td>'
        body += "</tr>"
    st.html(f"""<style>
        .agenda {{ table-layout: fixed; }}
        .agenda th, .agenda td {{ padding: 4px; vertical-align: top; }}
        .agenda td {{ height: 84px; }}
        .agenda .out {{ opacity: .4; }}
        .agenda .out.red {{ opacity: .75; }}
        .agenda .red {{ background: #fef2f2; color: #111827; }}
        .agenda .red span {{ color: #b91c1c; font-weight: 700; }}
        .agenda .off, .agenda .note {{ font-size: 12px; line-height: 1.25; margin-top: 2px; color: #b91c1c; }}
        .agenda .note {{ color: inherit; opacity: .7; }}
        .agenda .today span {{ background: #111827; color: #fff; border-radius: 4px; padding: 1px 6px; }}
        .agenda .t {{ font-size: 13px; margin-top: 3px; padding: 1px 5px; border-radius: 4px;
                      overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
        .agenda .done {{ text-decoration: line-through; opacity: .6; }}
        .agenda i, .days i {{ font-style: normal; }}
        .days {{ display: none; }}
        /* A phone's cells are too narrow for names: show codes there and the names in a list below. */
        @media (max-width: 640px) {{
            .agenda td {{ height: 52px; }}
            .agenda :is(i, .off, .note) {{ display: none; }}
            .agenda :is(th, td) {{ padding: 2px; }}
            .agenda .t {{ font-size: 11px; padding: 1px 2px; text-overflow: clip; }}
            .days {{ display: block; margin-top: 12px; }}
            .days .day {{ display: flex; gap: 12px; padding: 6px 0; border-top: 1px solid #9ca3af66; }}
            .days .day > b {{ min-width: 1.5em; }}
            .days .day > div {{ flex: 1; min-width: 0; font-size: 14px; }}
            .days .t {{ margin-top: 3px; padding: 2px 8px; border-radius: 4px; overflow-wrap: anywhere; }}
            .days .off::after {{ content: " (libur)"; }}
            .days .done {{ text-decoration: line-through; opacity: .6; }}
        }}
    </style><table class="grid agenda">{body}</table><div class="days">{details}</div>""")
    if days_off is None:
        st.warning("Hari libur belum tampil karena Google Calendar tidak bisa dihubungi. Cek internet, coba lagi 5 menit lagi.")
    if undated := len(by_day.get(None, [])):
        st.caption(f"{undated} tugas tanpa tenggat tidak tampil di kalender.")


with db.session() as con:
    uid = ui.user_id()
    actor = get_actor(con, uid)
    st.title("Tugas")
    if "task.view" not in actor.permissions:
        # Every role may see the holidays, even one without tasks.
        show_calendar([], {})
        st.stop()
    styles = projects.styles(con, uid)
    visible = {t["project_id"]: t["project"] for t in tasks.list_tasks(con, uid, sort="project")}
    search, project, status, sort, view = st.container(key="filters").columns([3, 2, 2, 2, 2])
    keyword = search.text_input("Cari judul atau proyek")
    in_project = project.selectbox("Proyek", [None, *visible], format_func=lambda i: visible.get(i, "Semua"))
    only = status.selectbox("Status", [None, *tasks.STATUSES], format_func=lambda s: tasks.STATUSES.get(s, "Semua"))
    sort_by = sort.selectbox("Urutkan", list(SORT_LABELS), format_func=SORT_LABELS.get)
    mode = view.segmented_control("Tampilan", list(VIEW_LABELS), format_func=VIEW_LABELS.get,
                                  default=actor.task_view) or actor.task_view
    found = tasks.list_tasks(con, uid, keyword, sort_by, only, in_project)
    if mode == "calendar":
        show_calendar(found, styles)
    elif found:
        show_list(con, uid, found, styles)
    else:
        st.info("Tidak ada tugas yang cocok." if keyword or only or in_project else "Belum ada tugas.")
