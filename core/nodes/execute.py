"""
core/nodes/execute.py — Executor Node (Real SQL Execution + Render Scenario)

Runs the validated SQL query against the live database using SQLAlchemy.
On success, classifies the result shape (table / chart / normal) for the
chat UI via deterministic heuristics — no LLM involved.
"""

import logging
from typing import Any

from models.state import GraphState
from tools.analyst_read_tools import execute_sql_query
from tools.speaker_tools import detect_visualization_type, pick_chart_axes

logger = logging.getLogger(__name__)


def execute_node(state: GraphState) -> dict[str, Any]:
    """Executor: Run the validated SQL query against the connected database.

    Uses execute_sql_query which returns rows as dicts on success,
    or a single-element list with an 'error' key on failure.

    On success the node also refines ``scenario_type`` (overriding the
    guardrail's default "normal") and, for chart-shaped results, sets
    ``chart_config`` with the axes to plot.

    Returns:
        State update containing db_results (list of row dicts),
        scenario_type / chart_config, and error (str) if execution failed.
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

    # ── Classify the result shape for rendering (D5 fix) ──
    scenario: str = detect_visualization_type(state.get("user_query", ""), results)
    update: dict[str, Any] = {"db_results": results, "scenario_type": scenario}
    if scenario == "chart":
        chart_config: dict[str, str] | None = pick_chart_axes(results)
        if chart_config:
            update["chart_config"] = chart_config
            logger.info("Executor: chart scenario — axes %s.", chart_config)
        else:
            # No sensible axes after all — downgrade to a table
            update["scenario_type"] = "table"
    logger.info("Executor: render scenario — %s.", update["scenario_type"])

    return update
