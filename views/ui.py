# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Pieces shared by the pages."""
from __future__ import annotations

import html
import re
from typing import Callable

import streamlit as st

from core import colors
from core.access import Actor
from core.errors import AgendaError


def apply_theme(actor: Actor | None) -> None:
    page, menu, text, table = actor.theme if actor else colors.DEFAULT_THEME
    on_menu, on_text = colors.readable_on(menu), colors.readable_on(text)
    # Inputs, buttons and tables keep their own light background, so they also keep dark text.
    st.html(f"""<style>
        .stApp {{ background: {page}; }}
        .stMainBlockContainer {{ padding-top: 5rem; color: {text}; }}
        .stMainBlockContainer :is(label, summary, [data-testid="stMetric"], [data-testid="stCaptionContainer"],
            [data-testid="stText"], [data-testid="stMarkdownContainer"]) {{ color: {text}; }}
        .stMainBlockContainer button [data-testid="stMarkdownContainer"] {{ color: inherit; }}
        .stMainBlockContainer button:is([kind^="secondary"], [data-variant="segmented_control"]) {{ background: #fff !important; color: #1f2937 !important; }}
        .stMainBlockContainer button[data-variant="segmented_control"][data-selected="true"] {{ background: {text} !important; color: {on_text} !important; }}
        .stMainBlockContainer button[role="tab"] {{ color: {text}; }}
        .stMainBlockContainer :is(input, textarea) {{ color: #1f2937; }}
        .stMainBlockContainer [data-testid="stText"] * {{ color: {text}; }}
        .stMainBlockContainer [data-testid="stAlert"] [data-testid="stMarkdownContainer"] {{ color: #1f2937; }}
        [data-testid="stColorPickerBlock"] {{ border: 1px solid #9ca3af; }}
        /* Streamlit gives an open expander a light header, which hides light text. */
        .stMainBlockContainer summary, .stMainBlockContainer summary:hover {{ background: transparent !important; color: {text}; }}
        h1, h2, h3 {{ color: {text}; }}
        [data-testid="stHeader"], [data-testid="stSidebar"] {{ background: {menu}; }}
        [data-testid="stHeader"] :is(a, button, span), [data-testid="stSidebar"] :is(a, button, span) {{ color: {on_menu}; }}
        /* Equal margins keep the menu in the middle, clear of the toolbar buttons on the right. */
        [data-testid="stTopNav"] {{ flex: 1; justify-content: center; margin: 0 110px; }}
        [data-testid="stTopNav"] + div {{ position: absolute; right: 16px; min-width: 0; }}
        .stMainBlockContainer button[kind^="primary"] {{ background: {text}; border-color: {text}; color: {on_text}; }}
        /* The watcher has nothing to show, so it must not leave a gap. */
        .stVerticalBlock > div:has(> .st-key-notify), .st-key-notify {{ position: absolute; height: 0; overflow: hidden; }}
        #notify-toggle {{ background: #fff; color: #1f2937; border: 1px solid #d1d5db; border-radius: 8px;
                          padding: 8px 14px; font: inherit; cursor: pointer; }}
        #notify-toggle:disabled {{ opacity: .7; cursor: default; }}
        .grid {{ width: 100%; border-collapse: collapse; background: {table}; color: {colors.readable_on(table)}; }}
        .grid th {{ background: {menu}; color: {on_menu}; }}
        .grid th, .grid td {{ border: 1px solid #9ca3af66; padding: 6px 10px; text-align: left; }}
        /* Streamlit stacks all columns on phones; short fields fit side by side. */
        @media (max-width: 900px) {{
            .st-key-filters [data-testid="stColumn"] {{ flex: 1 1 calc(33% - 1rem); min-width: calc(33% - 1rem); }}
        }}
        @media (max-width: 640px) {{
            .stMainBlockContainer {{ padding-left: 1rem; padding-right: 1rem; }}
            h1 {{ font-size: 1.8rem !important; }}
            :is(.st-key-filters, .st-key-metrics, .st-key-scheme, .st-key-theme, .st-key-month) [data-testid="stColumn"] {{
                flex: 1 1 calc(50% - 1rem); min-width: calc(50% - 1rem); }}
            .st-key-month [data-testid="stColumn"]:nth-child(2) {{ order: -1; min-width: 100%; }}
        }}
    </style>""")


def table(rows: list[dict]) -> None:
    """st.dataframe is drawn on a canvas that CSS cannot colour, so tables are plain HTML."""
    cells = lambda tag, values: "".join(f"<{tag}>{html.escape(str(v))}</{tag}>" for v in values)
    body = "".join(f"<tr>{cells('td', row.values())}</tr>" for row in rows)
    st.html(f'<div style="overflow-x:auto"><table class="grid"><tr>{cells("th", rows[0])}</tr>{body}</table></div>')


def project_bar(style: dict) -> str:
    return (f'<div style="background:{style["color"]};color:{style["text_color"]};border-radius:6px;padding:3px 10px;'
            f'font-size:14px"><b>{html.escape(style["code"])}</b>&ensp;{html.escape(style["name"])}</div>')


def user_id() -> int:
    if "user_id" not in st.session_state:
        st.stop()
    return st.session_state.user_id


def run(action: Callable[[], object], success: str) -> None:
    """Do one change, then reload the page so every list shows the new data."""
    try:
        action()
    except AgendaError as e:
        st.error(str(e))
        return
    st.session_state.flash = success
    st.rerun()


def show_flash() -> None:
    if message := st.session_state.pop("flash", None):
        st.toast(message, icon=":material/check_circle:")


def plain(text: str) -> str:
    """Escape Markdown, so a title typed by one user cannot add links or images for another."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~$:])", r"\\\1", text).replace("\n", "  \n")
