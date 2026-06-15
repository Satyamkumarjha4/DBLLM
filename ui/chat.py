"""
ui/chat.py
Renders the main chat interface — welcome state, message history, and input handling.
"""

import time
import streamlit as st


_MOCK_RESPONSES = [
    "This is a placeholder response. LLM integration coming in Phase 4.",
    "I'd normally generate a SQL query for you here — hang tight for Phase 4! 🚀",
    "Great question! Once the LLM pipeline is wired up, I'll translate that into SQL and run it against your database.",
]


def _get_mock_response(index: int) -> str:
    """Cycle through mock responses for visual variety."""
    return _MOCK_RESPONSES[index % len(_MOCK_RESPONSES)]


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
            st.markdown(message["content"])

    # Chat input
    if prompt := st.chat_input("Ask a question about your data…"):
        # Append & display user message
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # Simulate AI thinking
        with st.chat_message("assistant"):
            with st.spinner("Thinking…"):
                time.sleep(1.5)  # artificial latency to mimic LLM
            mock_response = _get_mock_response(len(st.session_state.messages))
            st.markdown(mock_response)

        # Persist assistant message
        st.session_state.messages.append({"role": "assistant", "content": mock_response})
