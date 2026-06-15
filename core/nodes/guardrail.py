"""
core/nodes/guardrail.py — Guardrail Node

First node in the pipeline. Determines if the user's query is within
the scope of the connected database before proceeding to the planner.
"""

import logging
import time
from typing import Any

from models.state import GraphState
from mocks.mock_data import get_mock_data

logger = logging.getLogger(__name__)


def guardrail_node(state: GraphState) -> dict[str, Any]:
    """Guardrail: Check whether the user's query is database-related.

    Uses get_mock_data to determine the scenario and sets the
    is_in_scope flag accordingly.

    Returns:
        State update containing is_in_scope (bool) and the scenario data.
    """
    logging.info("Executing Guardrail Node...")
    time.sleep(1.5)

    user_query: str = state.get("user_query", "")
    scenario = get_mock_data(user_query)

    is_in_scope: bool = scenario.get("is_in_scope", True)

    if not is_in_scope:
        logging.info("Guardrail: Query is OUT OF SCOPE — routing to speaker.")
        return {
            "is_in_scope": is_in_scope,
            "scenario_type": scenario.get("scenario_type", "out_of_scope"),
            "final_response": scenario.get("final_response", ""),
        }

    logging.info("Guardrail: Query is IN SCOPE — routing to planner.")
    return {
        "is_in_scope": is_in_scope,
        "scenario_type": scenario.get("scenario_type", "normal"),
    }
