"""
core/nodes/analyst.py — Analyst Node

Generates the SQL query from the planner's output.
In Phase 3 this returns mock SQL from the matched scenario.
"""

import logging
import time
from typing import Any

from models.state import GraphState
from mocks.mock_data import get_mock_data

logger = logging.getLogger(__name__)


def analyst_node(state: GraphState) -> dict[str, Any]:
    """Analyst: Generate the SQL query from the planner's output.

    In Phase 3 this returns the generated_sql from the matched mock scenario.
    Phase 4 will invoke the Groq LLM with the planner output and schema context.

    Returns:
        State update containing the generated_sql string.
    """
    logging.info("Executing Analyst Node...")
    time.sleep(1.5)

    user_query: str = state.get("user_query", "")
    scenario = get_mock_data(user_query)

    generated_sql = scenario.get("generated_sql", "")
    logging.info("Analyst: Generated SQL — %s", generated_sql)

    return {"generated_sql": generated_sql}
