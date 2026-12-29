# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Admin: activity of the last 24 hours, grouped by hour."""
import streamlit as st

from core import db, logs
from views import ui

st.title("Log")
with db.session() as con:
    hours = logs.by_hour(con, ui.user_id())
if not hours:
    st.info("Belum ada log.")
for number, (hour, entries) in enumerate(hours.items()):
    with st.expander(f"{hour} WIB ({len(entries)})", expanded=number == 0):
        ui.table([{"Jam": e["time"], "Akun": f"{e['full_name']} ({e['username']})", "Aktivitas": e["action"]} for e in entries])
