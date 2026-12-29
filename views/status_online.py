# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Admin: who is online now."""
import streamlit as st

from core import accounts, clock, db
from views import ui


@st.fragment(run_every=60)
def table(uid: int) -> None:
    with db.session() as con:
        rows = accounts.presence(con, uid)
    st.metric("Online sekarang", sum(r["online"] for r in rows))
    ui.table([{"Nama": r["full_name"], "Role": r["role"], "Status": "Online" if r["online"] else "Offline",
                   "Terakhir aktif (WIB)": clock.to_wib(r["last_seen"])} for r in rows])


st.title("Status online")
table(ui.user_id())
