"""
core/nodes/validate.py — Validator Node

Safety gate that inspects the generated SQL for dangerous operations
before allowing execution. This node uses deterministic logic (no LLM).
"""

import logging
from typing import Any

from models.state import GraphState
from tools.analyst_read_tools import validate_sql_syntax

logger = logging.getLogger(__name__)


def validate_node(state: GraphState) -> dict[str, Any]:
    """Validator: Safety gate that inspects the generated SQL.

    Calls validate_sql_syntax to check for dangerous keywords
    (DROP, DELETE, UPDATE, ALTER, TRUNCATE, CREATE, INSERT).
    Explicitly clears any previous error on success to prevent stale
    error state from persisting across retry loops.

    Returns:
        State update with is_sql_valid (bool) and error (str).
    """
    logger.info("Executing Validator Node...")

    sql: str = state.get("generated_sql", "")

    if not sql:
        logger.warning("Validator: No SQL generated — marking as invalid.")
        return {
            "is_sql_valid": False,
            "error": "No SQL query was generated. Please try rephrasing your question.",
        }

    is_valid: bool = validate_sql_syntax(sql)

    if is_valid:
        logger.info("Validator: SQL is SAFE — proceeding to executor.")
        return {"is_sql_valid": True, "error": ""}

    logger.warning("Validator: DANGEROUS SQL detected — blocking execution.")
    return {
        "is_sql_valid": False,
        "error": "The generated SQL contains potentially dangerous operations and was blocked for safety.",
    }
