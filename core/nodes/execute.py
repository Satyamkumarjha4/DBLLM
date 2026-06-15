"""
core/nodes/execute.py — Executor Node

Runs the validated SQL query against the database.
In Phase 3 this returns mock db_results from the matched scenario.
"""

import logging
import time
from typing import Any

from models.state import GraphState
from mocks.mock_data import get_mock_data
from tools.analyst_read_tools import execute_mock_query

logger = logging.getLogger(__name__)


def execute_node(state: GraphState) -> dict[str, Any]:
    """Executor: Run the validated SQL query against the database.

    In Phase 3 this pulls db_results from the matched mock scenario.
    Phase 4 will use real SQLAlchemy execution.

    Returns:
        State update containing db_results (list of row dicts).
    """
    logging.info("Executing Executor Node...")
    time.sleep(1.5)

    user_query: str = state.get("user_query", "")
    scenario = get_mock_data(user_query)
    sql: str = state.get("generated_sql", "")

    mock_results = scenario.get("db_results")
    results: list[dict[str, Any]] = execute_mock_query(sql, mock_results)

    logging.info("Executor: Retrieved %d result rows.", len(results))
    return {"db_results": results}
