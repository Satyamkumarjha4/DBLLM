"""
core/nodes/intent_classifier.py — Intent Classifier Node (Phase W4)

Lightweight LLM node that fires immediately after the Guardrail node.
Classifies the user's query as:
  • READ    → query continues to the Planner → Analyst (existing SELECT path)
  • WRITE   → query continues to the Planner → Write Form Builder (new write path)
  • BLOCKED → destructive operation (DELETE/DDL); routed to Speaker with rejection

Uses the guardrail LLM persona (temperature=0.0) for speed and cost-efficiency.
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import HumanMessage

from config.llm_config import get_llm_client
from core.prompts.intent_prompts import INTENT_CLASSIFIER_PROMPT
from models.state import GraphState

logger = logging.getLogger(__name__)

_BLOCKED_RESPONSE = (
    "🚫 I'm sorry, but that operation is not permitted. "
    "Deleting or structurally altering the database is disabled for safety. "
    "You can **view data** (ask questions) or **add/update records**. "
    "Please try a different request!"
)


def intent_classifier_node(state: GraphState) -> dict[str, Any]:
    """Intent Classifier: classify the query as READ, WRITE, or BLOCKED.

    Runs after the Guardrail node confirms the query is in-scope.
    A BLOCKED classification short-circuits the pipeline directly to the
    Speaker node with a pre-written rejection message.

    Note: Langfuse callbacks are inherited from graph.invoke() config.

    Returns:
        State update containing query_intent and (for BLOCKED) final_response.
    """
    logger.info("Executing Intent Classifier Node...")

    user_query: str = state.get("user_query", "")
    schema_summary: str = state.get("schema_summary", "")

    prompt_text: str = INTENT_CLASSIFIER_PROMPT.format(
        schema_summary=schema_summary,
        user_query=user_query,
    )

    llm, fallback_engaged = get_llm_client(persona="guardrail")  # reuse cheap guardrail model

    try:
        response = llm.invoke([HumanMessage(content=prompt_text)])
        classification: str = response.content.strip().upper()
        # Normalize: extract only the first word in case the model adds explanation
        classification = classification.split()[0] if classification else "READ"
    except Exception as exc:
        logger.error("Intent Classifier LLM call failed: %s — defaulting to READ.", exc)
        classification = "READ"

    logger.info("Intent Classifier: classification = %s", classification)

    if "BLOCKED" in classification:
        logger.info("Intent Classifier: BLOCKED — routing to speaker.")
        return {
            "query_intent": "blocked",
            "is_in_scope": False,
            "scenario_type": "out_of_scope",
            "final_response": _BLOCKED_RESPONSE,
            "fallback_engaged": fallback_engaged,
        }

    if "WRITE" in classification:
        logger.info("Intent Classifier: WRITE intent detected.")
        return {
            "query_intent": "write",
            "scenario_type": "write",
            "fallback_engaged": fallback_engaged,
        }

    # Default: READ
    logger.info("Intent Classifier: READ intent — continuing to planner.")
    return {
        "query_intent": "read",
        "fallback_engaged": fallback_engaged,
    }
