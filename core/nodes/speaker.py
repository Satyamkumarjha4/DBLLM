"""
core/nodes/speaker.py — Speaker Node

Produces a human-readable final response from the pipeline results.
Handles both error states (from validation) and success states,
as well as out-of-scope rejections from the guardrail.
"""

import logging
import time
from typing import Any

from models.state import GraphState
from mocks.mock_data import get_mock_data

logger = logging.getLogger(__name__)


def speaker_node(state: GraphState) -> dict[str, Any]:
    """Speaker: Produce a human-readable final response.

    Checks for errors first (from the validation gate), then
    checks if a final_response was already set (by guardrail for
    out-of-scope queries), and finally formats the db_results
    using the mock scenario's final_response.

    Returns:
        State update containing the final_response string.
    """
    logging.info("Executing Speaker Node...")
    time.sleep(1.5)

    error: str = state.get("error", "")

    if error:
        logging.info("Speaker: Rendering error response.")
        return {
            "final_response": (
                f"⚠️ I was unable to execute your query. Reason: {error}. "
                "Please rephrase your question or contact an administrator."
            )
        }

    # If final_response was already set by guardrail (out-of-scope), keep it
    existing_response = state.get("final_response", "")
    if existing_response:
        logging.info("Speaker: Using pre-set response (guardrail/out-of-scope).")
        return {"final_response": existing_response}

    # Normal flow — build response from scenario mock data
    user_query: str = state.get("user_query", "")
    scenario = get_mock_data(user_query)

    final_response = scenario.get("final_response", "")
    db_results: list[dict[str, Any]] = state.get("db_results", [])

    if not final_response:
        final_response = (
            f"Based on your query, here are the results: {db_results}. "
            "Let me know if you'd like to explore this further!"
        )

    logging.info("Speaker: Final response prepared.")
    return {"final_response": final_response}
