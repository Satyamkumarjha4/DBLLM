"""
ui/styles.py
Injects custom CSS into the Streamlit app to upgrade the visual experience.
"""

import streamlit as st


def inject_custom_css():
    """Inject a polished CSS stylesheet into the Streamlit app."""
    st.markdown(
        """
        <style>
        /* ── Import Google Font ── */
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

        /* ── Global ── */
        html, body, [class*="css"] {
            font-family: 'Inter', sans-serif;
        }

        /* ── Sidebar ── */
        section[data-testid="stSidebar"] {
            background: linear-gradient(180deg, #0f1729 0%, #1a2742 100%);
            border-right: 1px solid rgba(255,255,255,0.06);
        }
        section[data-testid="stSidebar"] * {
            color: #e2e8f0 !important;
        }
        /* --- START FIX FOR LIGHT MODE INSIDE SIDEBAR --- */
        /* Make the text typed into the input boxes visible white */
        section[data-testid="stSidebar"] input[type="text"],
        section[data-testid="stSidebar"] input[type="password"] {
            color: #ffffff !important;
        }
        /* Make the cursor visible */
        section[data-testid="stSidebar"] input[type="text"]::placeholder,
        section[data-testid="stSidebar"] input[type="password"]::placeholder {
            color: #d1d5db !important; /* Light gray placeholder */
        }
        /* Force the labels/titles to stay visible light gray */
        section[data-testid="stSidebar"] label, 
        section[data-testid="stSidebar"] p {
            color: #e2e8f0 !important;
        }
        /* --- END FIX --- */
        section[data-testid="stSidebar"] .stSelectbox label,
        section[data-testid="stSidebar"] .stTextInput label,
        section[data-testid="stSidebar"] .stRadio label {
            font-weight: 500;
            font-size: 0.85rem;
            letter-spacing: 0.02em;
        }

        /* ── Sidebar Connect Button ── */
        section[data-testid="stSidebar"] .stFormSubmitButton button {
            background: linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%);
            color: #ffffff !important;
            border: none;
            border-radius: 10px;
            padding: 0.6rem 1.2rem;
            font-weight: 600;
            font-size: 0.9rem;
            letter-spacing: 0.03em;
            transition: all 0.3s ease;
            box-shadow: 0 4px 15px rgba(99,102,241,0.3);
        }
        section[data-testid="stSidebar"] .stFormSubmitButton button:hover {
            transform: translateY(-1px);
            box-shadow: 0 6px 20px rgba(99,102,241,0.45);
        }

        /* ── Sidebar Disconnect Button ── */
        section[data-testid="stSidebar"] button[kind="secondary"] {
            background: rgba(239, 68, 68, 0.15);
            color: #fca5a5 !important;
            border: 1px solid rgba(239, 68, 68, 0.3);
            border-radius: 10px;
            font-weight: 600;
            transition: all 0.3s ease;
        }
        section[data-testid="stSidebar"] button[kind="secondary"]:hover {
            background: rgba(239, 68, 68, 0.3);
        }

        /* ── Status badge ── */
        .status-badge {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            padding: 8px 16px;
            border-radius: 20px;
            font-size: 0.85rem;
            font-weight: 600;
            letter-spacing: 0.03em;
        }
        .status-connected {
            background: rgba(34, 197, 94, 0.15);
            color: #4ade80 !important;
            border: 1px solid rgba(34, 197, 94, 0.3);
        }
        .status-disconnected {
            background: rgba(239, 68, 68, 0.12);
            color: #f87171 !important;
            border: 1px solid rgba(239, 68, 68, 0.25);
        }

        /* ── Main header area ── */
        .main-header {
            text-align: center;
            padding: 1rem 0 0.5rem 0;
        }
        .main-header h1 {
            font-weight: 700;
            font-size: 2rem;
            background: linear-gradient(135deg, #6366f1, #a78bfa, #c084fc);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
            margin-bottom: 0.2rem;
        }
        .main-header p {
            color: #94a3b8;
            font-size: 0.95rem;
            font-weight: 400;
        }

        /* ── Chat bubbles ── */
        .stChatMessage[data-testid="stChatMessage"] {
            border-radius: 16px;
            padding: 1rem 1.25rem;
            margin-bottom: 0.75rem;
            border: 1px solid rgba(255,255,255,0.04);
            backdrop-filter: blur(10px);
        }

        /* ── Welcome / empty-state card ── */
        .welcome-card {
            text-align: center;
            padding: 3rem 2rem;
            border-radius: 20px;
            background: linear-gradient(145deg, rgba(99,102,241,0.08), rgba(139,92,246,0.06));
            border: 1px solid rgba(99,102,241,0.15);
            margin: 3rem auto;
            max-width: 620px;
        }
        .welcome-card h2 {
            font-size: 1.6rem;
            font-weight: 700;
            margin-bottom: 0.6rem;
            background: linear-gradient(135deg, #818cf8, #c084fc);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
        }
        .welcome-card p {
            color: #94a3b8;
            font-size: 1rem;
            line-height: 1.6;
        }
        .welcome-card .step {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            background: rgba(255,255,255,0.05);
            padding: 6px 14px;
            border-radius: 10px;
            margin: 4px;
            font-size: 0.85rem;
            color: #cbd5e1;
            border: 1px solid rgba(255,255,255,0.06);
        }

        /* ── Info boxes in sidebar ── */
        .db-info-box {
            background: rgba(99, 102, 241, 0.1);
            border: 1px solid rgba(99, 102, 241, 0.2);
            border-radius: 12px;
            padding: 12px 16px;
            margin: 8px 0;
            font-size: 0.82rem;
            line-height: 1.5;
            color: #c7d2fe !important;
        }
        .db-info-box strong {
            color: #a5b4fc !important;
        }

        /* ── Write Form Card ── */
        .write-form-card {
            background: linear-gradient(135deg, rgba(99,102,241,0.10), rgba(139,92,246,0.07));
            border: 1px solid rgba(99,102,241,0.40);
            border-radius: 18px;
            padding: 24px 28px 20px 28px;
            margin: 12px 0 20px 0;
            backdrop-filter: blur(14px);
            box-shadow: 0 4px 24px rgba(99,102,241,0.12);
        }
        .write-form-header {
            font-size: 1.15rem;
            font-weight: 700;
            color: #a78bfa;
            margin-bottom: 3px;
            display: flex;
            align-items: center;
            gap: 8px;
        }
        .write-form-subtitle {
            font-size: 0.85rem;
            color: #94a3b8;
            margin-bottom: 18px;
            line-height: 1.5;
        }
        .write-form-table-badge {
            display: inline-flex;
            align-items: center;
            gap: 4px;
            background: rgba(99,102,241,0.18);
            color: #c4b5fd;
            border: 1px solid rgba(99,102,241,0.30);
            border-radius: 8px;
            padding: 2px 10px;
            font-size: 0.78rem;
            font-weight: 600;
            letter-spacing: 0.04em;
            margin-left: 8px;
        }
        .prefilled-hint {
            font-size: 0.73rem;
            color: #818cf8;
            margin-top: -10px;
            margin-bottom: 4px;
            font-style: italic;
        }
        .fk-hint {
            font-size: 0.73rem;
            color: #64748b;
            margin-top: -10px;
            margin-bottom: 4px;
        }
        .write-form-divider {
            border: none;
            border-top: 1px solid rgba(99,102,241,0.18);
            margin: 16px 0;
        }
        /* Submit / Cancel button area */
        .write-form-actions {
            display: flex;
            gap: 12px;
            margin-top: 8px;
        }
        /* write_success scenario response */
        .write-success-banner {
            display: flex;
            align-items: center;
            gap: 10px;
            background: rgba(34,197,94,0.10);
            border: 1px solid rgba(34,197,94,0.25);
            border-radius: 12px;
            padding: 14px 18px;
            color: #4ade80;
            font-weight: 500;
            margin: 6px 0;
        }

        /* ── Hide Streamlit branding ── */
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}
        header[data-testid="stHeader"] {
            background: transparent;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
