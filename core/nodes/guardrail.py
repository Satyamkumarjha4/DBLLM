"""
core/nodes/guardrail.py — Guardrail Node (Phase 5 — Dynamic Context)

First node in the pipeline.  Classifies whether the user's query is
within scope of the connected database.

Phase 5 change: uses the pre-computed ``schema_summary`` from GraphState
(lightweight one-liners, no sample rows) instead of dumping the full schema.
This eliminates token overflow for large databases.

Langfuse tracing is handled at the graph.invoke() level — the callback
handler auto-propagates to all LLM calls within this node.
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import HumanMessage

from config.llm_config import get_llm_client
from core.prompts.guardrail_prompts import GUARDRAIL_SCOPE_PROMPT
from models.state import GraphState

logger = logging.getLogger(__name__)


def guardrail_node(state: GraphState) -> dict[str, Any]:
    """Guardrail: Check whether the user's query is database-related.

    Receives the lightweight ``schema_summary`` from state — NOT the full
    schema — to stay well within the guardrail model's tiny token budget
    (max_tokens=50, context window < 2K per MODELS.md).

    Note: Langfuse callbacks are inherited from graph.invoke() config —
    no need to pass them explicitly here.

    Returns:
        State update containing is_in_scope (bool) and scenario_type.
    """
    logger.info("Executing Guardrail Node...")

    user_query: str = state.get("user_query", "")

    # ── Use the pre-computed lightweight summary (Task 3) ──
    schema_summary: str = state.get("schema_summary", "")
    if not schema_summary:
        # Defensive fallback: build summary from full schema if somehow missing
        schema: dict[str, Any] = state.get("db_schema_context", {})
        schema_summary = "\n".join(
            f"• {t}: {info.get('description', 'No description')} "
            f"(columns: {', '.join(c['name'] for c in info.get('columns', []))})"
            for t, info in schema.items()
        )

    # ── Build prompt ──
    prompt_text: str = GUARDRAIL_SCOPE_PROMPT.format(
        schema_summary=schema_summary,
        user_query=user_query,
    )

    # ── Invoke LLM (callbacks propagated from graph config) ──
    llm, fallback_engaged_guardrail = get_llm_client(persona="guardrail")

    try:
        response = llm.invoke([HumanMessage(content=prompt_text)])
        classification: str = response.content.strip().upper()
    except Exception as exc:
        logger.error("Guardrail LLM call failed: %s — defaulting to IN_SCOPE", exc)
        classification = "IN_SCOPE"

    is_in_scope: bool = "OUT_OF_SCOPE" not in classification

    if not is_in_scope:
        logger.info("Guardrail: Query is OUT OF SCOPE — routing to speaker.")
        return {
            "is_in_scope": False,
            "scenario_type": "out_of_scope",
            "fallback_engaged": fallback_engaged_guardrail,
            "final_response": (
                "🚫 I'm sorry, but that question doesn't seem to be related to "
                "the connected database. I can only help with questions about "
                "your data. Please try rephrasing your question!"
            ),
        }

    logger.info("Guardrail: Query is IN SCOPE — routing to planner.")
    return {
        "is_in_scope": True,
        "scenario_type": "normal",
        "fallback_engaged": fallback_engaged_guardrail,
    }