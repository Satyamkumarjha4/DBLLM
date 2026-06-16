"""
models/chat_memory.py — SQLite-backed Chat Memory (Phase 5)

Provides a lightweight, persistent chat history store using Python's
built-in ``sqlite3`` module.  Replaces the naive ``st.session_state.messages``
list that caused Streamlit to freeze when large ``db_results`` blobs were
stored in memory.

Design decisions:
  • Raw ``db_results`` arrays are NEVER stored — only the user query, the
    LLM's final markdown response, and a compact table preview (≤ 10 rows).
  • The DB file is stored in the user's app data directory under
    ``~/.dbllm/chat_history.db`` so it survives page reloads.
  • Thread-safety: each call opens and closes its own connection (Streamlit
    can run callbacks from multiple threads).
  • ``session_id`` enables per-database-session isolation so history from
    a previous connection does not bleed into a new one.

Table schema:
    chat_history (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id  TEXT    NOT NULL,
        role        TEXT    NOT NULL,      -- 'user' | 'assistant'
        content     TEXT    NOT NULL,      -- markdown response text
        scenario_type TEXT,               -- 'table' | 'chart' | 'normal' | 'out_of_scope'
        table_preview TEXT,              -- JSON: up to 10 rows (no blobs)
        created_at  TEXT    DEFAULT (datetime('now'))
    )
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── DB file location ──
_DB_DIR: Path = Path.home() / ".dbllm"
_DB_PATH: Path = _DB_DIR / "chat_history.db"

# Number of table rows to store as a compact preview
_PREVIEW_ROW_LIMIT: int = 10


def _get_connection() -> sqlite3.Connection:
    """Open a new SQLite connection to the chat history database."""
    _DB_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(_DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_chat_db() -> None:
    """Create the ``chat_history`` table if it does not already exist.

    Safe to call multiple times (idempotent).
    """
    conn = _get_connection()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chat_history (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id    TEXT    NOT NULL,
                role          TEXT    NOT NULL,
                content       TEXT    NOT NULL,
                scenario_type TEXT,
                table_preview TEXT,
                created_at    TEXT    DEFAULT (datetime('now'))
            )
        """)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_session ON chat_history (session_id, id)"
        )
        conn.commit()
        logger.debug("chat_memory: DB initialized at %s", _DB_PATH)
    finally:
        conn.close()


def save_message(
    session_id: str,
    role: str,
    content: str,
    scenario_type: str = "normal",
    db_results: list[dict[str, Any]] | None = None,
) -> None:
    """Persist a single chat message to SQLite.

    CRITICAL: ``db_results`` is NEVER stored in full.  Only a compact
    preview of up to ``_PREVIEW_ROW_LIMIT`` rows is serialized and stored,
    and only for 'assistant' messages that produced tabular output.

    Args:
        session_id:    Unique identifier for the current DB connection session.
        role:          ``'user'`` or ``'assistant'``.
        content:       The markdown text to persist (user query or LLM response).
        scenario_type: Scenario from pipeline (table/chart/normal/out_of_scope).
        db_results:    Raw query results — ONLY a preview slice is stored.
    """
    table_preview: str | None = None

    if role == "assistant" and db_results:
        try:
            preview_rows = db_results[:_PREVIEW_ROW_LIMIT]
            table_preview = json.dumps(preview_rows, default=str)
        except Exception as exc:
            logger.warning("chat_memory: failed to serialize table preview: %s", exc)
            table_preview = None

    conn = _get_connection()
    try:
        conn.execute(
            """
            INSERT INTO chat_history (session_id, role, content, scenario_type, table_preview)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_id, role, content, scenario_type, table_preview),
        )
        conn.commit()
    except Exception as exc:
        logger.error("chat_memory: failed to save message: %s", exc)
    finally:
        conn.close()


def load_messages(session_id: str) -> list[dict[str, Any]]:
    """Load all messages for a given session, ordered by insertion time.

    Returns a list of dicts compatible with Streamlit's chat rendering
    pattern (keys: role, content, scenario_type, table_preview).

    Args:
        session_id: Session to load messages for.

    Returns:
        List of message dicts, oldest first.
    """
    conn = _get_connection()
    try:
        cursor = conn.execute(
            """
            SELECT role, content, scenario_type, table_preview
            FROM chat_history
            WHERE session_id = ?
            ORDER BY id ASC
            """,
            (session_id,),
        )
        messages: list[dict[str, Any]] = []
        for row in cursor:
            msg: dict[str, Any] = {
                "role": row["role"],
                "content": row["content"],
                "scenario_type": row["scenario_type"] or "normal",
            }
            if row["table_preview"]:
                try:
                    msg["table_preview"] = json.loads(row["table_preview"])
                except json.JSONDecodeError:
                    msg["table_preview"] = None
            else:
                msg["table_preview"] = None
            messages.append(msg)
        return messages
    except Exception as exc:
        logger.error("chat_memory: failed to load messages: %s", exc)
        return []
    finally:
        conn.close()


def clear_session(session_id: str) -> None:
    """Delete all messages for a given session.

    Args:
        session_id: Session to clear.
    """
    conn = _get_connection()
    try:
        conn.execute(
            "DELETE FROM chat_history WHERE session_id = ?",
            (session_id,),
        )
        conn.commit()
        logger.info("chat_memory: cleared session '%s'.", session_id)
    except Exception as exc:
        logger.error("chat_memory: failed to clear session: %s", exc)
    finally:
        conn.close()
