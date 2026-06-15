"""
ui/sidebar.py
Renders the sidebar with database connection form, validation, and status indicator.
"""

import time
import streamlit as st


def _build_connection_uri(engine: str, host: str, port: str, user: str, password: str, dbname: str) -> str:
    """Construct a database URI from individual fields."""
    driver = "postgresql+psycopg2" if engine == "PostgreSQL" else "mysql+pymysql"
    pwd_part = f":{password}" if password else ""
    return f"{driver}://{user}{pwd_part}@{host}:{port}/{dbname}"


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

            submitted = st.form_submit_button("⚡ Connect", use_container_width=True)

        # ── Validation & simulated connection ──
        if submitted:
            errors: list[str] = []

            if input_mode == "Connection String (URI)":
                if not uri.strip():
                    errors.append("Connection string cannot be empty.")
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

            if errors:
                for err in errors:
                    st.error(err, icon="🚫")
                st.session_state.connected = False
            else:
                # Build the resolved URI for future use
                resolved_uri = (
                    uri.strip()
                    if input_mode == "Connection String (URI)"
                    else _build_connection_uri(engine, host.strip(), port.strip(), user.strip(), password, dbname.strip())
                )
                with st.spinner("Connecting to database…"):
                    time.sleep(1.2)  # simulate latency
                st.session_state.connected = True
                st.session_state.connected_engine = engine
                st.session_state.connection_uri = resolved_uri
                st.toast("Database connected successfully!", icon="✅")

        # ── Disconnect button (when connected) ──
        if st.session_state.connected:
            if st.button("Disconnect", use_container_width=True, key="disconnect_btn"):
                st.session_state.connected = False
                st.session_state.pop("connection_uri", None)
                st.session_state.pop("connected_engine", None)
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
