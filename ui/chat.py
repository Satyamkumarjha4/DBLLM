"""
ui/chat.py — Phase W Chat Interface (Write Operations + Smart Modal Form)

Key changes over Phase 5:
  1. Detects ``write_pending`` in graph results and stores ``write_form_spec``
     in ``st.session_state`` — the graph ends early and the UI renders the form.
  2. ``_render_write_form()`` renders a styled inline form card with:
       • Typed input widgets per column (text, number, date, checkbox, selectbox)
       • Live FK dropdowns populated from the database
       • Pre-filled values extracted from the user's query shown in highlighted fields
       • Validation of required fields before submission
  3. On form submit → ``_execute_write_from_form()`` calls ``write_executor_node``
     directly (no re-invocation of full graph pipeline).
  4. Chat input is disabled while a write form is pending.
"""

from __future__ import annotations

import datetime
import uuid
from typing import Any

import pandas as pd
import streamlit as st

from config.observability import get_langfuse_handler
from core.graph import app as graph_app
from core.nodes.write_executor import write_executor_node
from models.chat_memory import init_chat_db, load_messages, save_message
from models.state import GraphState
from tools.analyst_create_tools import fetch_current_row, fetch_fk_options


# ─────────────────────────────────────────────────────────────────────────────
# Rendering helpers (READ path — unchanged)
# ─────────────────────────────────────────────────────────────────────────────
def _render_result(
    scenario_type: str,
    final_response: str,
    table_preview: list | None = None,
    chart_config: dict | None = None,
) -> None:
    """Render the final response based on the scenario type."""
    if scenario_type == "write_success":
        st.markdown(
            f'<div class="write-success-banner">✅ {final_response}</div>',
            unsafe_allow_html=True,
        )
        return

    st.markdown(final_response)

    if not table_preview:
        return

    df = pd.DataFrame(table_preview)
    if scenario_type == "chart" and chart_config:
        x_col, y_col = chart_config["x"], chart_config["y"]
        if x_col in df.columns and y_col in df.columns:
            st.bar_chart(df, x=x_col, y=y_col, use_container_width=True)
            return
    st.dataframe(df, use_container_width=True, hide_index=True)


def _render_history(session_id: str) -> None:
    """Load and render all persisted messages for this session."""
    messages = load_messages(session_id)
    for msg in messages:
        with st.chat_message(msg["role"]):
            if msg["role"] == "assistant":
                _render_result(
                    scenario_type=msg.get("scenario_type", "normal"),
                    final_response=msg.get("content", ""),
                    table_preview=msg.get("table_preview"),
                    chart_config=msg.get("chart_config"),
                )
            else:
                st.markdown(msg["content"])


# ─────────────────────────────────────────────────────────────────────────────
# Write Form Widget builder
# ─────────────────────────────────────────────────────────────────────────────
def _widget_for_field(
    field: dict[str, Any],
    connection_uri: str,
    field_idx: int,
) -> Any:
    """Render the appropriate Streamlit widget for a single form field.

    Args:
        field:          Field spec dict from write_form_spec["fields"].
        connection_uri: Live DB URI for FK option fetching.
        field_idx:      Index used to make widget keys unique.

    Returns:
        The value collected from the widget.
    """
    col_name: str = field["column"]
    label: str = field.get("label", col_name)
    col_type: str = (field.get("type") or "VARCHAR").upper()
    nullable: bool = field.get("nullable", True)
    prefilled = field.get("prefilled_value")
    from_db: bool = field.get("_from_db", False)
    fk_spec: dict | None = field.get("fk")
    widget_key = f"write_field_{field_idx}_{col_name}"

    # ── Required indicator ──
    req_suffix = "" if nullable else " *"
    display_label = f"{label}{req_suffix}"

    def _prefill_hint() -> None:
        """Render the appropriate pre-fill hint below a widget."""
        if prefilled is None:
            return
        if from_db:
            st.markdown(
                '<div class="prefilled-hint" style="color:#34d399">📦 Current DB value</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="prefilled-hint">✨ Pre-filled from your query</div>',
                unsafe_allow_html=True,
            )

    # ── FK → selectbox with live options ──
    if fk_spec:
        referred_table = fk_spec.get("referred_table", "")
        referred_column = fk_spec.get("referred_column", "")
        display_column = fk_spec.get("display_column")

        options = fetch_fk_options(referred_table, referred_column, display_column, connection_uri)
        option_labels = [opt["label"] for opt in options]
        option_values = [opt["value"] for opt in options]

        # Find pre-selected index if prefilled
        default_idx = 0
        if prefilled is not None and option_values:
            try:
                default_idx = option_values.index(prefilled)
            except ValueError:
                default_idx = 0

        st.markdown(
            f'<div class="fk-hint">🔗 Linked to <strong>{referred_table}</strong></div>',
            unsafe_allow_html=True,
        )

        if not option_labels:
            value = st.text_input(display_label, value=str(prefilled or ""), key=widget_key)
        else:
            selected_label = st.selectbox(
                display_label,
                options=option_labels,
                index=default_idx,
                key=widget_key,
            )
            # Return the underlying PK value, not the display label
            if selected_label in option_labels:
                value = option_values[option_labels.index(selected_label)]
            else:
                value = None

        _prefill_hint()
        return value

    # ── Boolean ──
    if "BOOL" in col_type:
        default_bool = bool(prefilled) if prefilled is not None else False
        value = st.checkbox(display_label, value=default_bool, key=widget_key)
        _prefill_hint()
        return value

    # ── Date / DateTime ──
    if "DATE" in col_type or "TIME" in col_type:
        default_date = datetime.date.today()
        if prefilled:
            try:
                if isinstance(prefilled, str):
                    default_date = datetime.date.fromisoformat(prefilled[:10])
            except ValueError:
                pass
        value = st.date_input(display_label, value=default_date, key=widget_key)
        _prefill_hint()
        return value

    # ── Numeric ──
    if any(t in col_type for t in ("INT", "FLOAT", "REAL", "NUMERIC", "DECIMAL", "DOUBLE")):
        is_integer = "INT" in col_type
        if is_integer:
            default_num: int = 0
            if prefilled is not None:
                try:
                    default_num = int(float(str(prefilled)))
                except (ValueError, TypeError):
                    default_num = 0
            value = st.number_input(display_label, value=default_num, step=1, key=widget_key)
        else:
            default_flt: float = 0.0
            if prefilled is not None:
                try:
                    default_flt = float(str(prefilled))
                except (ValueError, TypeError):
                    default_flt = 0.0
            value = st.number_input(display_label, value=default_flt, step=0.01, key=widget_key)
        _prefill_hint()
        return value

    # ── Default: text input ──
    default_str = str(prefilled) if prefilled is not None else ""
    value = st.text_input(display_label, value=default_str, key=widget_key)
    _prefill_hint()
    return value


# ─────────────────────────────────────────────────────────────────────────────
# Main write form renderer
# ─────────────────────────────────────────────────────────────────────────────
def _render_write_form(form_spec: dict[str, Any], connection_uri: str) -> dict[str, Any] | str | None:
    """Render the write data-entry form inside a styled card.

    Returns:
        dict  — collected form values when the user clicks Submit.
        "cancelled" — when the user clicks Cancel.
        None  — form is displayed but not yet submitted.
    """
    operation: str = form_spec.get("operation", "insert").upper()
    target_table: str = form_spec.get("target_table", "Unknown Table")
    fields: list[dict] = form_spec.get("fields", [])
    where_clause: dict | None = form_spec.get("where_clause")

    # ── For UPDATE: fetch existing row from DB and merge into prefilled_value ──
    current_db_row: dict = {}
    if operation == "UPDATE" and where_clause:
        where_col = where_clause.get("column", "")
        where_val = where_clause.get("value")
        if where_col and where_val is not None:
            current_db_row = fetch_current_row(target_table, where_col, where_val, connection_uri)

    # Merge DB values into fields: DB row takes priority, LLM prefill is fallback
    if current_db_row:
        for field in fields:
            col = field["column"]
            if col in current_db_row:
                # Always use the live DB value so user sees what's currently stored
                field["prefilled_value"] = current_db_row[col]
                field["_from_db"] = True   # marker for the hint label

    visible_fields = [f for f in fields if not f.get("hidden", False)]

    op_emoji = "➕" if operation == "INSERT" else "✏️"
    op_label = "Insert New Record" if operation == "INSERT" else "Update Record"

    st.markdown(
        f"""
        <div class="write-form-card">
            <div class="write-form-header">
                {op_emoji} {op_label}
                <span class="write-form-table-badge">📋 {target_table}</span>
            </div>
            <div class="write-form-subtitle">
                {"Fill in the details below. Fields marked with * are required." if operation == "INSERT"
                 else f"Update the fields below. Filtering on: <strong>{where_clause['column'] if where_clause else 'N/A'} = {where_clause['value'] if where_clause else 'N/A'}</strong>"}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.form(key="write_data_form", clear_on_submit=False):
        collected: dict[str, Any] = {}

        # Render fields in 2-column layout for wide screens
        cols = st.columns(2)
        for idx, field in enumerate(visible_fields):
            with cols[idx % 2]:
                val = _widget_for_field(field, connection_uri, idx)
                collected[field["column"]] = val

        st.markdown('<hr class="write-form-divider">', unsafe_allow_html=True)

        col_submit, col_cancel, _ = st.columns([1, 1, 3])
        with col_submit:
            submitted = st.form_submit_button(
                f"{'➕ Insert' if operation == 'INSERT' else '✏️ Update'}",
                type="primary",
                use_container_width=True,
            )
        with col_cancel:
            cancelled = st.form_submit_button(
                "✖ Cancel",
                type="secondary",
                use_container_width=True,
            )

        if cancelled:
            return "cancelled"

        if submitted:
            # Validate required fields
            errors = []
            for field in visible_fields:
                if not field.get("nullable", True):
                    val = collected.get(field["column"])
                    if val is None or str(val).strip() == "":
                        errors.append(f"**{field['label']}** is required.")
            if errors:
                for err in errors:
                    st.error(err)
                return None
            return collected

    return None


# ─────────────────────────────────────────────────────────────────────────────
# Direct write execution (called after form submit, bypasses full graph)
# ─────────────────────────────────────────────────────────────────────────────
def _execute_write_from_form(
    form_spec: dict[str, Any],
    form_values: dict[str, Any],
    connection_uri: str,
    user_query: str,
    db_schema_context: dict[str, Any],
    schema_summary: str,
    chat_session_id: str,
) -> None:
    """Execute the write operation from form values and render the result.

    Calls write_executor_node directly with the collected form values.
    Does NOT re-invoke the full LangGraph pipeline.
    """
    with st.chat_message("assistant"):
        with st.status("Writing data...", expanded=True) as status:
            st.write("⚡ Building and executing write statement...")

            # Build a minimal state for the write executor
            executor_state: GraphState = {
                "user_query": user_query,
                "connection_uri": connection_uri,
                "db_schema_context": db_schema_context,
                "schema_summary": schema_summary,
                "write_form_spec": form_spec,
                "write_form_values": form_values,
                "write_pending": False,
            }

            result = write_executor_node(executor_state)
            status.update(label="✅ Write complete!", state="complete", expanded=False)

        final_response: str = result.get(
            "final_response",
            "✅ Record written successfully.",
        )
        error: str = result.get("error", "")
        scenario_type = "write_success" if not error else "normal"

        if error:
            st.error(f"⚠️ {error}")
            final_response = f"Write operation failed: {error}"
            scenario_type = "normal"
        else:
            _render_result("write_success", final_response)

    save_message(
        session_id=chat_session_id,
        role="assistant",
        content=final_response,
        scenario_type=scenario_type,
        db_results=None,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Main render function
# ─────────────────────────────────────────────────────────────────────────────
def render_chat_interface() -> None:
    """Render either the welcome empty-state or the active chat interface."""

    # ── Header ──
    st.markdown(
        '<div class="main-header">'
        "<h1>💬 DBLLM</h1>"
        "<p>Chat with your database using natural language</p>"
        "</div>",
        unsafe_allow_html=True,
    )

    # ── Not connected → show welcome card ──
    if not st.session_state.connected:
        st.markdown(
            '<div class="welcome-card">'
            "<h2>Welcome to DBLLM</h2>"
            "<p>Your AI-powered conversational SQL assistant.<br>"
            "Connect a database to start asking questions in plain English.</p>"
            "<br>"
            '<span class="step">1️⃣ Choose your engine</span>'
            '<span class="step">2️⃣ Enter credentials</span>'
            '<span class="step">3️⃣ Click Connect</span>'
            "</div>",
            unsafe_allow_html=True,
        )
        st.chat_input("Connect a database to start chatting…", disabled=True)
        return

    # ── Ensure stable session identifiers ──
    if "langfuse_session_id" not in st.session_state:
        st.session_state.langfuse_session_id = str(uuid.uuid4())

    if "chat_session_id" not in st.session_state:
        init_chat_db()
        st.session_state.chat_session_id = st.session_state.langfuse_session_id

    chat_session_id: str = st.session_state.chat_session_id

    # ── Retrieve DB context ──
    schema_context = st.session_state.get("db_schema_context", {})
    schema_summary = st.session_state.get("schema_summary", "")
    connection_uri = st.session_state.get("connection_uri", "")

    # ── Connected → render persisted chat history ──
    _render_history(chat_session_id)

    # ── Check for a pending write form ──
    if st.session_state.get("write_pending"):
        form_spec = st.session_state["write_form_spec"]
        user_query = st.session_state.get("write_user_query", "")

        form_result = _render_write_form(form_spec, connection_uri)

        if form_result == "cancelled":
            # Clear pending state and show info
            st.session_state.pop("write_pending", None)
            st.session_state.pop("write_form_spec", None)
            st.session_state.pop("write_user_query", None)
            with st.chat_message("assistant"):
                st.info("✖️ Write operation cancelled. Feel free to ask another question!")
            save_message(
                session_id=chat_session_id,
                role="assistant",
                content="✖️ Write operation cancelled.",
                scenario_type="normal",
                db_results=None,
            )
            st.rerun()

        elif form_result is not None and isinstance(form_result, dict):
            # User submitted — execute and clear pending state
            form_values = form_result
            pending_spec = st.session_state.pop("write_form_spec")
            st.session_state.pop("write_pending", None)
            st.session_state.pop("write_user_query", None)

            _execute_write_from_form(
                form_spec=pending_spec,
                form_values=form_values,
                connection_uri=connection_uri,
                user_query=user_query,
                db_schema_context=schema_context,
                schema_summary=schema_summary,
                chat_session_id=chat_session_id,
            )
            st.rerun()

        # While form is pending, block chat input
        st.chat_input("Complete the form above to continue…", disabled=True)
        return

    # ── Normal chat input (no pending form) ──
    if prompt := st.chat_input("Ask a question about your data…"):

        # ── Display & persist user message ──
        with st.chat_message("user"):
            st.markdown(prompt)
        save_message(
            session_id=chat_session_id,
            role="user",
            content=prompt,
        )

        # ── Invoke the LangGraph pipeline with live status ──
        with st.chat_message("assistant"):
            with st.status("Processing query...", expanded=True) as status:
                st.write("🛡️ Running guardrail check...")
                st.write("🎯 Classifying intent...")
                st.write("📝 Planning query...")
                st.write("🔍 Analyzing schema & generating SQL or form spec...")
                st.write("✅ Validating & executing...")
                st.write("🗣️ Formatting response...")

                # ── Build LangGraph config with Langfuse callbacks ──
                graph_config: dict = {}
                langfuse_handler = get_langfuse_handler()
                if langfuse_handler:
                    graph_config = {
                        "callbacks": [langfuse_handler],
                        "run_name": "dbllm-query",
                        "metadata": {
                            "langfuse_session_id": st.session_state.langfuse_session_id,
                            "langfuse_tags": ["dbllm", "text-to-sql"],
                        },
                    }

                result = graph_app.invoke(
                    {
                        "user_query": prompt,
                        "db_schema_context": schema_context,
                        "schema_summary": schema_summary,
                        "connection_uri": connection_uri,
                    },
                    config=graph_config,
                )

                status.update(label="✅ Query processed!", state="complete", expanded=False)

                # ── Check for write form spec ──
                if result.get("write_pending") and result.get("write_form_spec"):
                    # Save pending state — render form on next rerun
                    st.session_state["write_pending"] = True
                    st.session_state["write_form_spec"] = result["write_form_spec"]
                    st.session_state["write_user_query"] = prompt

                    # Show a brief "form incoming" message in the chat bubble
                    st.info(
                        "✍️ **Write operation detected!** "
                        "Please fill in the details in the form below."
                    )
                    # Persist a placeholder message
                    save_message(
                        session_id=chat_session_id,
                        role="assistant",
                        content="✍️ Write operation form presented to user.",
                        scenario_type="write",
                        db_results=None,
                    )
                    st.rerun()
                    return

                # ── Normal READ response ──
                final_response: str = result.get("final_response", "No response generated.")
                scenario_type: str = result.get("scenario_type", "normal")
                db_results: list | None = result.get("db_results")
                chart_config: dict | None = result.get("chart_config")

                table_preview: list | None = db_results[:10] if db_results else None
                _render_result(scenario_type, final_response, table_preview, chart_config)

        # ── Persist assistant message ──
        save_message(
            session_id=chat_session_id,
            role="assistant",
            content=result.get("final_response", ""),
            scenario_type=result.get("scenario_type", "normal"),
            db_results=table_preview if db_results else None,
        )
