"""
core/nodes/planner.py — Planner Node

Determines which tables and joins are needed to answer the user's query.
In Phase 3 this returns mock planner output from the matched scenario.
"""

import logging
import time
from typing import Any

from models.state import GraphState
from mocks.mock_data import get_mock_data

logger = logging.getLogger(__name__)


def planner_node(state: GraphState) -> dict[str, Any]:
    """Planner: Determine which tables and joins are needed.

    In Phase 3 this returns the planner_output from the matched mock scenario.
    Phase 4 will invoke the Groq LLM with a structured output schema.

    Returns:
        State update containing the planner_output dict.
    """
    logging.info("Executing Planner Node...")
    time.sleep(1.5)

    user_query: str = state.get("user_query", "")
    scenario = get_mock_data(user_query)

    planner_output = scenario.get("planner_output", {})

    # FUTURE-PROOFING FOR PHASE 4:
    # If the output is a Pydantic model (has model_dump), cast it to a dict.
    if hasattr(planner_output, "model_dump"):
        planner_output = planner_output.model_dump()
    elif hasattr(planner_output, "dict"):
        planner_output = planner_output.dict()

    logging.info("Planner: Identified tables — %s", planner_output.get("table_names", []))

    return {"planner_output": planner_output}
