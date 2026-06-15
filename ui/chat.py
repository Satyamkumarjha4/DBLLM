"""
ui/chat.py — Phase 3 Agentic Chat Interface

Renders the main chat interface with LangGraph pipeline integration.
Uses st.status() for live progress display and renders results
as tables, charts, or markdown based on the mock scenario type.
"""

import pandas as pd
import streamlit as st

from core.graph import app as graph_app
from mocks.mock_data import MOCK_SCHEMA_CONTEXT, get_mock_data


def _render_result(scenario_type: str, db_results: list | None, final_response: str):
    """Render the final response based on the scenario type.

    - table: st.dataframe
    - chart: st.bar_chart
    - normal/out_of_scope: st.markdown
    """
    st.markdown(final_response)

    if scenario_type == "table" and db_results:
        df = pd.DataFrame(db_results)
        st.dataframe(df, width="stretch", hide_index=True)

    elif scenario_type == "chart" and db_results:
        df = pd.DataFrame(db_results)
        st.bar_chart(df, x="grade", y="count", width="stretch")


def render_chat_interface():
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
        # Disabled chat input as a visual cue
        st.chat_input("Connect a database to start chatting…", disabled=True)
        return

    # ── Connected → full chat ──
    # Display chat history
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            if message["role"] == "assistant":
                _render_result(
                    scenario_type=message.get("scenario_type", "normal"),
                    db_results=message.get("db_results"),
                    final_response=message.get("content", ""),
                )
            else:
                st.markdown(message["content"])

    # Chat input
    if prompt := st.chat_input("Ask a question about your data…"):
        # Append & display user message
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # ── Invoke the LangGraph pipeline with live status ──
        schema_context = st.session_state.get("db_schema_context", MOCK_SCHEMA_CONTEXT)

        with st.chat_message("assistant"):
            with st.status("Processing query...", expanded=True) as status:
                # Determine scenario for progress messages
                scenario = get_mock_data(prompt)

                st.write("🛡️ Running guardrail check...")
                st.write("📝 Planning query...")
                if scenario.get("is_in_scope"):
                    st.write("🔍 Analyzing schema & generating SQL...")
                    st.write("✅ Validating SQL safety...")
                    st.write("⚡ Executing query...")
                else:
                    st.write("🚫 Query is out of scope — skipping SQL generation.")

                st.write("🗣️ Formatting response...")

                # Actually invoke the graph
                result = graph_app.invoke({
                    "user_query": prompt,
                    "db_schema_context": schema_context,
                })

                status.update(label="✅ Query processed!", state="complete", expanded=False)

            # Extract results
            final_response = result.get("final_response", "No response generated.")
            scenario_type = result.get("scenario_type", "normal")
            db_results = result.get("db_results")

            # Render the appropriate output
            _render_result(scenario_type, db_results, final_response)

        # Persist assistant message with metadata for replay
        st.session_state.messages.append({
            "role": "assistant",
            "content": final_response,
            "scenario_type": scenario_type,
            "db_results": db_results,
        })
