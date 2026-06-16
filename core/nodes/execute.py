"""
core/nodes/execute.py — Executor Node (Phase 4 — Real SQL Execution)

Runs the validated SQL query against the live database using SQLAlchemy.
"""

import logging
from typing import Any

from models.state import GraphState
from tools.analyst_read_tools import execute_sql_query

logger = logging.getLogger(__name__)


def execute_node(state: GraphState) -> dict[str, Any]:
    """Executor: Run the validated SQL query against the connected database.

    Uses execute_sql_query which returns rows as dicts on success,
    or a single-element list with an 'error' key on failure.

    Returns:
        State update containing db_results (list of row dicts)
        and error (str) if execution failed.
    """
    logger.info("Executing Executor Node...")

    sql: str = state.get("generated_sql", "")
    uri: str = state.get("connection_uri", "")

    if not uri:
        logger.error("Executor: No connection URI available.")
        return {
            "db_results": [],
            "error": "No database connection URI found. Please reconnect.",
        }

    results: list[dict[str, Any]] = execute_sql_query(sql, uri)

    # Check if the execution returned an error
    if results and "error" in results[0]:
        error_msg: str = results[0]["error"]
        logger.error("Executor: SQL execution error — %s", error_msg)
        return {
            "db_results": [],
            "error": f"SQL execution failed: {error_msg}",
        }

    logger.info("Executor: Retrieved %d result rows.", len(results))
    return {"db_results": results}
