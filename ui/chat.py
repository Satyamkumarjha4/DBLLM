"""
ui/chat.py — Phase 5 Chat Interface (SQLite Memory + Dynamic Context)

Phase 5 refactors:
  1. Chat history is read/written via ``models.chat_memory`` (SQLite) instead
     of purely relying on ``st.session_state.messages``.
  2. CRITICAL: Raw ``db_results`` are NEVER stored or re-rendered from history.
     Only the user query, the LLM's final markdown, and a compact table preview
     (≤ 10 rows) are persisted, eliminating Streamlit UI freeze.
  3. ``schema_summary`` is passed to ``graph_app.invoke()`` so the Guardrail
     and Planner nodes receive the lightweight context (Task 3).

Langfuse tracing:
  • Passes the CallbackHandler at the graph.invoke() level so the entire
    pipeline (all LLM calls in all nodes) is captured as a single trace.
  • Sets trace metadata (session_id, user_id, tags) for filtering in the
    Langfuse dashboard.
"""

from __future__ import annotations

import uuid

import pandas as pd
import streamlit as st

from config.observability import get_langfuse_handler
from core.graph import app as graph_app
from models.chat_memory import init_chat_db, load_messages, save_message


# ─────────────────────────────────────────────────────────────────────────────
# Rendering helpers
# ─────────────────────────────────────────────────────────────────────────────
def _render_result(
    scenario_type: str,
    final_response: str,
    table_preview: list | None = None,
) -> None:
    """Render the final response based on the scenario type.

    Args:
        scenario_type:  Pipeline scenario (table/chart/normal/out_of_scope).
        final_response: LLM markdown response text.
        table_preview:  Compact row list (≤ 10 rows) — used for re-rendering
                        history WITHOUT the full raw db_results blob.
    """
    st.markdown(final_response)

    if table_preview:
        df = pd.DataFrame(table_preview)

        if scenario_type == "table":
            st.dataframe(df, use_container_width=True, hide_index=True)

        elif scenario_type == "chart":
            if "grade" in df.columns and "count" in df.columns:
                st.bar_chart(df, x="grade", y="count", use_container_width=True)
            else:
                st.dataframe(df, use_container_width=True, hide_index=True)


def _render_history(session_id: str) -> None:
    """Load and render all persisted messages for this session.

    Uses the SQLite-backed ``load_messages`` so the in-memory
    session_state list is NOT the source of truth for re-rendering.
    Only the compact ``table_preview`` (≤ 10 rows) is re-rendered —
    NOT the full raw ``db_results`` array.
    """
    messages = load_messages(session_id)
    for msg in messages:
        with st.chat_message(msg["role"]):
            if msg["role"] == "assistant":
                _render_result(
                    scenario_type=msg.get("scenario_type", "normal"),
                    final_response=msg.get("content", ""),
                    table_preview=msg.get("table_preview"),
                )
            else:
                st.markdown(msg["content"])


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
        # Fallback: if sidebar didn't set it (e.g. page reload), use langfuse id
        init_chat_db()
        st.session_state.chat_session_id = st.session_state.langfuse_session_id

    chat_session_id: str = st.session_state.chat_session_id

    # ── Connected → render persisted chat history (no raw blobs) ──
    _render_history(chat_session_id)

    # ── Chat input ──
    if prompt := st.chat_input("Ask a question about your data…"):

        # ── Display & persist user message ──
        with st.chat_message("user"):
            st.markdown(prompt)
        save_message(
            session_id=chat_session_id,
            role="user",
            content=prompt,
        )

        # ── Retrieve context from session state ──
        schema_context = st.session_state.get("db_schema_context", {})
        schema_summary = st.session_state.get("schema_summary", "")
        connection_uri = st.session_state.get("connection_uri", "")

        # ── Invoke the LangGraph pipeline with live status ──
        with st.chat_message("assistant"):
            with st.status("Processing query...", expanded=True) as status:
                st.write("🛡️ Running guardrail check...")
                st.write("📝 Planning query...")
                st.write("🔍 Analyzing schema & generating SQL...")
                st.write("✅ Validating SQL safety...")
                st.write("⚡ Executing query...")
                st.write("🗣️ Formatting response...")

                # ── Build LangGraph config with Langfuse callbacks + metadata ──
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

                # Invoke the graph — schema_summary enables dynamic context injection
                result = graph_app.invoke(
                    {
                        "user_query": prompt,
                        "db_schema_context": schema_context,
                        "schema_summary": schema_summary,   # Task 3
                        "connection_uri": connection_uri,
                    },
                    config=graph_config,
                )

                status.update(label="✅ Query processed!", state="complete", expanded=False)

            # ── Extract results ──
            final_response: str = result.get("final_response", "No response generated.")
            scenario_type: str = result.get("scenario_type", "normal")
            db_results: list | None = result.get("db_results")

            # Build a compact preview (≤ 10 rows) for rendering & storage.
            # NEVER pass the full db_results blob to the renderer or persistence layer.
            table_preview: list | None = (
                db_results[:10] if db_results else None
            )

            # ── Render the current response ──
            _render_result(scenario_type, final_response, table_preview)

        # ── Persist assistant message (compact preview only, NOT full db_results) ──
        save_message(
            session_id=chat_session_id,
            role="assistant",
            content=final_response,
            scenario_type=scenario_type,
            db_results=table_preview,   # already trimmed to ≤ 10 rows
        )
