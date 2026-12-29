# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Browser notifications: watch for news on every page, and the on/off button."""
import json
from pathlib import Path

import streamlit as st

from core import db, notices

_SCRIPT = Path(__file__).with_name("notify.js").read_text(encoding="utf-8")


def script(data: dict) -> str:
    # Titles are typed by users. Escaped like this, they can never close the script tag or become HTML.
    safe = json.dumps(data).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return f"<script>{_SCRIPT.strip()}({safe});</script>"


@st.fragment(run_every=30)
def watch(user_id: int) -> None:
    with db.session() as con:
        found = notices.current(con, user_id)
    st.html(script({"user": user_id, "notices": [n._asdict() for n in found]}), unsafe_allow_javascript=True)


def toggle(user_id: int) -> None:
    st.html('<button id="notify-toggle" type="button"></button>' + script({"user": user_id, "button": "notify-toggle"}),
            unsafe_allow_javascript=True)
