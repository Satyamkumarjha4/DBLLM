"""
main.py — DBLLM Application Entry Point

Orchestrates page config, custom styling, session state, sidebar, and chat interface.
Initializes the Langfuse singleton before any tracing-related imports.
"""

# ── MySQL compatibility shim ──────────────────────────────────────────────────
# PyMySQL is a pure-Python MySQL driver already in the project's dependencies.
# Calling install_as_MySQLdb() registers it under the 'MySQLdb' module name so
# that any code (or SQLAlchemy dialect) that does `import MySQLdb` succeeds
# even without the native mysqlclient C-extension installed.
try:
    import pymysql
    pymysql.install_as_MySQLdb()
except ImportError:
    pass  # pymysql not available — MySQL connections will fall back to native driver
# ─────────────────────────────────────────────────────────────────────────────

import streamlit as st

from config.observability import init_langfuse
from ui.styles import inject_custom_css
from ui.sidebar import render_sidebar
from ui.chat import render_chat_interface

# ── Initialize Langfuse (once at startup, before any tracing calls) ──
init_langfuse()

# ── Page Configuration (must be first Streamlit call) ──
st.set_page_config(
    page_title="DBLLM: Chat with your Database",
    page_icon="💬",
    layout="wide",
)

# ── Inject Custom CSS ──
inject_custom_css()

# ── Session State Initialization ──
if "messages" not in st.session_state:
    st.session_state.messages = []

if "connected" not in st.session_state:
    st.session_state.connected = False

# ── Render UI Components ──
render_sidebar()
render_chat_interface()
