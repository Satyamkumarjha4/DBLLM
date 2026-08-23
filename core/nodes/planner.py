"""
core/nodes/planner.py — Planner Node (Phase 5 — Dynamic Context)

Determines which tables and joins are needed to answer the user's query
using the LLM with structured output (PlannerOutput schema).

Phase 5 change: uses the pre-computed ``schema_summary`` from GraphState
(lightweight one-liners, no sample rows) instead of dumping the full schema
JSON.  This prevents token overflow and reduces planner latency.

Langfuse tracing is handled at the graph.invoke() level — the callback
handler auto-propagates to all LLM calls within this node.
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import HumanMessage

from config.llm_config import get_llm_client
from core.prompts.planner_prompts import PLANNER_PROMPT
from models.schemas import PlannerOutput
from models.state import GraphState

logger = logging.getLogger(__name__)


def planner_node(state: GraphState) -> dict[str, Any]:
    """Planner: Determine which tables and joins are needed.

    Receives the lightweight ``schema_summary`` from state — NOT the full
    JSON schema — to reduce token usage and stay within the planner model's
    8K context window (per MODELS.md).

    Note: Langfuse callbacks are inherited from graph.invoke() config —
    no need to pass them explicitly here.

    Returns:
        State update containing the planner_output dict.
    """
    logger.info("Executing Planner Node...")

    user_query: str = state.get("user_query", "")
    schema: dict[str, Any] = state.get("db_schema_context", {})

    # ── Use the pre-computed lightweight summary (Task 3) ──
    schema_summary: str = state.get("schema_summary", "")
    if not schema_summary:
        # Defensive fallback: build summary if somehow missing
        schema_summary = "\n".join(
            f"• {t}: {info.get('description', 'No description')} "
            f"(columns: {', '.join(c['name'] for c in info.get('columns', []))})"
            for t, info in schema.items()
        )

    # ── Build prompt using the lightweight summary ──
    prompt_text: str = PLANNER_PROMPT.format(
        schema_context=schema_summary,
        user_query=user_query,
    )

    # ── Invoke LLM with structured output (callbacks propagated from graph config) ──
    llm, fallback_engaged_planner = get_llm_client(persona="planner")
    structured_llm = llm.with_structured_output(PlannerOutput)

    try:
        result: PlannerOutput = structured_llm.invoke(
            [HumanMessage(content=prompt_text)],
        )
        planner_output: dict[str, Any] = result.model_dump()
    except Exception as exc:
        logger.warning("Planner tool-call invoke failed (%s) — trying json_mode fallback.", exc)
        try:
            json_llm = llm.with_structured_output(PlannerOutput, method="json_mode")
            result = json_llm.invoke([HumanMessage(content=prompt_text)])
            planner_output = result.model_dump()
        except Exception as json_exc:
            logger.error("Planner json_mode invoke also failed: %s — defaulting to all tables.", json_exc)
            # Fallback: use all tables
            planner_output = {
                "table_names": list(schema.keys()),
                "reasoning": f"LLM call failed ({exc}); defaulting to all tables.",
                "required_joins": None,
            }

    logger.info("Planner: Identified tables — %s", planner_output.get("table_names", []))
    return {
        "planner_output": planner_output,
        "fallback_engaged": fallback_engaged_planner,
    }