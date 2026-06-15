"""
core/nodes/validate.py — Validator Node

Safety gate that inspects the generated SQL for dangerous operations
before allowing execution.
"""

import logging
import time
from typing import Any

from models.state import GraphState
from tools.analyst_read_tools import validate_sql_syntax

logger = logging.getLogger(__name__)


def validate_node(state: GraphState) -> dict[str, Any]:
    """Validator: Safety gate that inspects the generated SQL.

    Calls validate_sql_syntax to check for DROP/DELETE/UPDATE keywords.
    Explicitly clears any previous error on success to prevent stale
    error state from persisting across retry loops.

    Returns:
        State update with is_sql_valid (bool) and error (str).
    """
    logging.info("Executing Validator Node...")
    time.sleep(1.5)

    sql: str = state.get("generated_sql", "")
    is_valid: bool = validate_sql_syntax(sql)

    if is_valid:
        logging.info("Validator: SQL is SAFE — proceeding to executor.")
        return {"is_sql_valid": True, "error": ""}

    logging.info("Validator: DANGEROUS SQL detected — blocking execution.")
    return {
        "is_sql_valid": False,
        "error": "Malicious SQL detected",
    }
