"""
core/nodes/speaker.py — Speaker Node (Phase 4 — LLM Integration)

Produces a human-readable final response from the pipeline results.
Handles error states (from validation/execution), out-of-scope rejections
(from guardrail), and normal success states.

Langfuse tracing is handled at the graph.invoke() level — the callback
handler auto-propagates to all LLM calls within this node.
"""

import json
import logging
from typing import Any

from langchain_core.messages import HumanMessage

from config.llm_config import get_llm_client
from core.prompts.speaker_prompts import SPEAKER_ERROR_PROMPT, SPEAKER_PROMPT
from models.schemas import SpeakerOutput
from models.state import GraphState

logger = logging.getLogger(__name__)


def speaker_node(state: GraphState) -> dict[str, Any]:
    """Speaker: Produce a human-readable final response.

    Flow:
      1. If error is set → invoke LLM with SPEAKER_ERROR_PROMPT
      2. If final_response already set (guardrail out-of-scope) → keep it
      3. Normal flow → invoke LLM with SPEAKER_PROMPT to summarise db_results

    Note: Langfuse callbacks are inherited from graph.invoke() config —
    no need to pass them explicitly here.

    Returns:
        State update containing the final_response string.
    """
    logger.info("Executing Speaker Node...")

    error: str = state.get("error", "")
    user_query: str = state.get("user_query", "")

    llm = get_llm_client(persona="speaker")
    structured_llm = llm.with_structured_output(SpeakerOutput)

    # ── 1. Error flow ──
    if error:
        logger.info("Speaker: Rendering error response via LLM.")
        try:
            prompt_text: str = SPEAKER_ERROR_PROMPT.format(
                user_query=user_query,
                error=error,
            )
            result: SpeakerOutput = structured_llm.invoke(
                [HumanMessage(content=prompt_text)],
            )
            return {"final_response": result.response}
        except Exception as exc:
            logger.error("Speaker LLM error-path failed: %s", exc)
            return {
                "final_response": (
                    f"⚠️ I was unable to process your query. Reason: {error}. "
                    "Please rephrase your question or try again."
                )
            }

    # ── 2. Pre-set response (guardrail out-of-scope) ──
    existing_response: str = state.get("final_response", "")
    if existing_response:
        logger.info("Speaker: Using pre-set response (guardrail/out-of-scope).")
        return {"final_response": existing_response}

    # ── 3. Normal flow — summarise db_results ──
    db_results: list[dict[str, Any]] = state.get("db_results", [])

    try:
        prompt_text = SPEAKER_PROMPT.format(
            user_query=user_query,
            db_results=json.dumps(db_results[:50], indent=2, default=str),
        )
        result = structured_llm.invoke(
            [HumanMessage(content=prompt_text)],
        )
        return {"final_response": result.response}
    except Exception as exc:
        logger.error("Speaker LLM normal-path failed: %s", exc)
        return {
            "final_response": (
                f"Based on your query, here are the results: {db_results[:20]}. "
                "Let me know if you'd like to explore this further!"
            )
        }
