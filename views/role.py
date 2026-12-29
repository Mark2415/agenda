# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Admin: see roles and add new ones."""
import streamlit as st

from core import accounts, db
from core.access import PERMISSIONS, require, role_permissions
from views import ui

with db.session() as con:
    uid = ui.user_id()
    require(con, uid, "role.manage")
    st.title("Role dan izin")
    ui.table([{"Role": r["name"], "Level": r["level"],
                   "Izin": ", ".join(label for key, label in PERMISSIONS.items() if key in role_permissions(con, r["id"]))}
                  for r in accounts.list_roles(con)])
    st.subheader("Tambah role")
    with st.form("role"):
        name = st.text_input("Nama role", max_chars=100)
        level = st.number_input("Level", 2, 99, 3)
        chosen = st.multiselect("Izin tambahan", list(PERMISSIONS), format_func=PERMISSIONS.get, placeholder="Pilih izin")
        if st.form_submit_button("Tambah", type="primary"):
            ui.run(lambda: accounts.create_role(con, uid, name, int(level), chosen), "Role ditambah.")
