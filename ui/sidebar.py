"""
ui/sidebar.py — Phase 4 Sidebar with Real Database Connection

Renders the sidebar with database connection form, validation, and status indicator.
On connect, extracts the real database schema via SQLAlchemy + LLM descriptions.

Phase 4: Removed mock bypass logic. All connections go through real schema extraction.
"""

import logging
import re
import urllib.parse

import streamlit as st

from models.chat_memory import clear_session, init_chat_db
from tools.init_tools import build_schema_summary, extract_database_schema

logger = logging.getLogger(__name__)


def _detect_and_sanitize_connection_uri(raw_uri: str, selected_engine: str) -> tuple[str, str]:
    """Clean, standardize, and auto-detect engine from a user-provided connection URI.

    Returns:
        tuple[str, str]: (sanitized_uri, detected_engine)
    """
    uri = raw_uri.strip()

    # 1. Detect engine from strong domain/port signals first
    if "neon.tech" in uri or "supabase.co" in uri or ":5432" in uri:
        detected_engine = "PostgreSQL"
    elif ":3306" in uri:
        detected_engine = "MySQL"
    elif uri.startswith("postgres://") or uri.startswith("postgresql://") or uri.startswith("postgresql+"):
        detected_engine = "PostgreSQL"
    elif uri.startswith("mysql://") or uri.startswith("mysql+"):
        detected_engine = "MySQL"
    else:
        detected_engine = selected_engine

    if detected_engine == "PostgreSQL":
        if uri.startswith("postgres://"):
            uri = "postgresql+psycopg2://" + uri[len("postgres://"):]
        elif uri.startswith("postgresql://"):
            uri = "postgresql+psycopg2://" + uri[len("postgresql://"):]
        elif uri.startswith("mysql://"):
            uri = "postgresql+psycopg2://" + uri[len("mysql://"):]
        elif uri.startswith("mysql+pymysql://"):
            uri = "postgresql+psycopg2://" + uri[len("mysql+pymysql://"):]
        elif not uri.startswith("postgresql+"):
            uri = "postgresql+psycopg2://" + uri

        # Remove channel_binding parameter if present (breaks PgBouncer / Neon poolers)
        if "channel_binding=" in uri:
            uri = re.sub(r"[?&]channel_binding=[^&]*", "", uri)
            if "?" not in uri and "&" in uri:
                uri = uri.replace("&", "?", 1)

    elif detected_engine == "MySQL":
        if uri.startswith("mysql://"):
            uri = "mysql+pymysql://" + uri[len("mysql://"):]
        elif uri.startswith("postgres://"):
            uri = "mysql+pymysql://" + uri[len("postgres://"):]
        elif uri.startswith("postgresql://"):
            uri = "mysql+pymysql://" + uri[len("postgresql://"):]
        elif uri.startswith("postgresql+psycopg2://"):
            uri = "mysql+pymysql://" + uri[len("postgresql+psycopg2://"):]
        elif not uri.startswith("mysql+"):
            uri = "mysql+pymysql://" + uri

    return uri, detected_engine


def _build_connection_uri(
    engine: str, host: str, port: str, user: str, password: str, dbname: str, ssl: bool = False
) -> str:
    """Construct a database URI from individual fields with proper URL encoding."""
    driver = "postgresql+psycopg2" if engine == "PostgreSQL" else "mysql+pymysql"
    safe_user = urllib.parse.quote_plus(user)
    safe_pwd = f":{urllib.parse.quote_plus(password)}" if password else ""
    ssl_param = "?sslmode=require" if (ssl and engine == "PostgreSQL") else ""
    return f"{driver}://{safe_user}{safe_pwd}@{host}:{port}/{dbname}{ssl_param}"


def render_sidebar():
    """Render the full sidebar UI: engine selector, connection form, and status badge."""

    with st.sidebar:
        # ── Title ──
        st.markdown("## 🗄️ Database Connection")

        # ── Supported databases info ──
        st.markdown(
            '<div class="db-info-box">'
            "<strong>Supported engines:</strong><br>"
            "• <strong>PostgreSQL</strong> (via psycopg2)<br>"
            "• <strong>MySQL</strong> (via PyMySQL)"
            "</div>",
            unsafe_allow_html=True,
        )

        # ── Engine selector (outside form so it can update placeholders dynamically) ──
        engine = st.selectbox("Database Engine", ["PostgreSQL", "MySQL"], key="db_engine")

        # ── Input mode toggle ──
        input_mode = st.radio(
            "Input Mode",
            ["Connection String (URI)", "Individual Fields"],
            horizontal=True,
            key="db_input_mode",
        )

        # ── Connection form ──
        with st.form("db_connection_form", clear_on_submit=False):
            if input_mode == "Connection String (URI)":
                uri = st.text_input(
                    "Connection String",
                    placeholder=(
                        "postgresql://user:pass@localhost:5432/mydb"
                        if engine == "PostgreSQL"
                        else "mysql://user:pass@localhost:3306/mydb"
                    ),
                    key="db_uri",
                )
                # Hidden placeholders so variables always exist
                host = port = user = password = dbname = ""
                ssl_enabled = False
            else:
                uri = ""
                host = st.text_input("Host", placeholder="localhost", key="db_host")
                port = st.text_input(
                    "Port",
                    placeholder="5432" if engine == "PostgreSQL" else "3306",
                    key="db_port",
                )
                user = st.text_input("User", placeholder="admin", key="db_user")
                password = st.text_input("Password", type="password", key="db_password")
                dbname = st.text_input("Database Name", placeholder="my_database", key="db_name")
                ssl_enabled = (
                    st.checkbox("Require SSL (sslmode=require)", value=False, key="db_ssl")
                    if engine == "PostgreSQL"
                    else False
                )

            submitted = st.form_submit_button("⚡ Connect", use_container_width=True)

        # ── Validation & connection ──
        if submitted:
            errors: list[str] = []
            resolved_uri: str = ""
            detected_engine: str = engine

            # Check if user accidentally pasted a full connection string into one of the individual fields
            pasted_uri = ""
            if input_mode == "Individual Fields":
                for val in [host.strip(), dbname.strip(), user.strip()]:
                    if "://" in val or ("@" in val and ("." in val or ":" in val)):
                        pasted_uri = val
                        break

            if pasted_uri:
                resolved_uri, detected_engine = _detect_and_sanitize_connection_uri(pasted_uri, engine)
            elif input_mode == "Connection String (URI)":
                if not uri.strip():
                    errors.append("Connection string cannot be empty.")
                else:
                    resolved_uri, detected_engine = _detect_and_sanitize_connection_uri(uri, engine)
            else:
                if not host.strip():
                    errors.append("**Host** is required.")
                if not port.strip():
                    errors.append("**Port** is required.")
                elif not port.strip().isdigit():
                    errors.append("**Port** must be a number.")
                if not user.strip():
                    errors.append("**User** is required.")
                if not dbname.strip():
                    errors.append("**Database Name** is required.")
                # Note: password is optional (some local DBs use trust auth)
                if not errors:
                    raw_built = _build_connection_uri(
                        engine,
                        host.strip(),
                        port.strip(),
                        user.strip(),
                        password,
                        dbname.strip(),
                        ssl=ssl_enabled,
                    )
                    resolved_uri, detected_engine = _detect_and_sanitize_connection_uri(raw_built, engine)

            if errors:
                for err in errors:
                    st.error(err, icon="🚫")
                st.session_state.connected = False
            else:
                # ── Real connection: extract schema via SQLAlchemy + LLM with live status ──
                with st.status("Connecting to database & extracting schema...", expanded=True) as status_box:
                    def _update_status(msg: str) -> None:
                        status_box.write(msg)

                    try:
                        logger.info("Initiating database connection from sidebar UI [engine=%s]...", detected_engine)
                        schema = extract_database_schema(
                            resolved_uri, progress_callback=_update_status
                        )
                        summary = build_schema_summary(schema)
                        st.session_state.connected = True
                        st.session_state.connected_engine = detected_engine
                        st.session_state.connection_uri = resolved_uri
                        st.session_state.db_schema_context = schema
                        st.session_state.schema_summary = summary  # Task 3
                        # Initialise SQLite chat memory and assign a fresh session
                        init_chat_db()
                        import uuid  # noqa: PLC0415
                        st.session_state.chat_session_id = str(uuid.uuid4())
                        table_count = len(schema)
                        status_box.update(
                            label=f"✅ Connected! Extracted schema for {table_count} table(s).",
                            state="complete",
                            expanded=False,
                        )
                        st.toast(
                            f"Connected! Extracted schema for {table_count} table(s).",
                            icon="✅",
                        )
                    except Exception as exc:
                        logger.error("Sidebar database connection failed: %s", exc)
                        status_box.update(
                            label=f"❌ Connection failed: {exc}",
                            state="error",
                            expanded=True,
                        )
                        st.error(
                            f"Connection failed: {exc}",
                            icon="🚫",
                        )
                        st.session_state.connected = False

        # ── Disconnect button (when connected) ──
        if st.session_state.connected:
            if st.button("Disconnect", use_container_width=True, key="disconnect_btn"):
                # Clear chat history from SQLite before disconnecting
                chat_session_id = st.session_state.get("chat_session_id", "")
                if chat_session_id:
                    from models.chat_memory import clear_session
                    clear_session(chat_session_id)
                
                st.session_state.connected = False
                st.session_state.pop("connection_uri", None)
                st.session_state.pop("connected_engine", None)
                st.session_state.pop("db_schema_context", None)
                st.session_state.pop("schema_summary", None)
                st.toast("Disconnected.", icon="🔌")
                st.rerun()

        # ── Status badge ──
        st.divider()
        if st.session_state.connected:
            engine_label = st.session_state.get("connected_engine", "DB")
            st.markdown(
                f'<div class="status-badge status-connected">🟢 Connected — {engine_label}</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="status-badge status-disconnected">🔴 Disconnected</div>',
                unsafe_allow_html=True,
            )
