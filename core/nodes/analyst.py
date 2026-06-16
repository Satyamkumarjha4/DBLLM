"""
core/nodes/analyst.py — Analyst Node (Phase 5 — Dynamic Context)

Generates a SELECT SQL query from the planner's output and schema context.
CRITICAL: The prompt explicitly forbids any mutating SQL statements.

Phase 5 change: the Analyst now receives ONLY the full schema details
(columns, types, sample data) for the specific tables identified by the
Planner.  Tables not mentioned in planner_output are excluded, keeping
the prompt well within the Analyst's 32K context window.

Langfuse tracing is handled at the graph.invoke() level — the callback
handler auto-propagates to all LLM calls within this node.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from langchain_core.messages import HumanMessage

from config.llm_config import get_llm_client
from core.prompts.analyst_prompts import ANALYST_PROMPT
from models.state import GraphState

logger = logging.getLogger(__name__)


def _extract_relevant_schema(
    full_schema: dict[str, Any],
    table_names: list[str],
) -> dict[str, Any]:
    """Return only the schema entries for the tables the Planner selected.

    If a table named by the Planner is not found in the full schema
    (e.g. LLM hallucinated the name), it is silently skipped.

    Falls back to the full schema if table_names is empty so the Analyst
    can still attempt query generation.

    Args:
        full_schema:  Complete schema dict from ``extract_database_schema``.
        table_names:  List of table names from ``planner_output``.

    Returns:
        Filtered schema dict containing only the relevant tables.
    """
    if not table_names:
        logger.warning("Analyst: Planner returned no tables — using full schema.")
        return full_schema

    relevant: dict[str, Any] = {
        t: full_schema[t]
        for t in table_names
        if t in full_schema
    }

    if not relevant:
        logger.warning(
            "Analyst: None of the planner tables %s found in schema — using full schema.",
            table_names,
        )
        return full_schema

    logger.info(
        "Analyst: Injecting schema for %d/%d tables: %s",
        len(relevant),
        len(full_schema),
        list(relevant.keys()),
    )
    return relevant


def analyst_node(state: GraphState) -> dict[str, Any]:
    """Analyst: Generate a SELECT SQL query from the planner's output.

    Injects ONLY the full schema details (columns, types, sample rows) for
    the tables the Planner identified, not the entire database schema.
    This keeps the prompt compact and prevents token overflow.

    Uses standard LLM invocation (not structured output) because the
    output is raw SQL text, not a JSON schema.

    Note: Langfuse callbacks are inherited from graph.invoke() config —
    no need to pass them explicitly here.

    Returns:
        State update containing the generated_sql string.
    """
    logger.info("Executing Analyst Node...")

    user_query: str = state.get("user_query", "")
    full_schema: dict[str, Any] = state.get("db_schema_context", {})
    planner: dict[str, Any] = state.get("planner_output", {})

    # ── Extract ONLY the relevant tables (Task 3) ──
    relevant_table_names: list[str] = planner.get("table_names", [])
    relevant_schema: dict[str, Any] = _extract_relevant_schema(
        full_schema, relevant_table_names
    )

    # ── Build prompt with focused schema ──
    prompt_text: str = ANALYST_PROMPT.format(
        schema_context=json.dumps(relevant_schema, indent=2, default=str),
        table_names=", ".join(relevant_table_names),
        reasoning=planner.get("reasoning", "N/A"),
        required_joins=planner.get("required_joins") or "None",
        user_query=user_query,
    )

    # ── Invoke LLM (callbacks propagated from graph config) ──
    llm = get_llm_client(persona="analyst")

    try:
        response = llm.invoke([HumanMessage(content=prompt_text)])
        generated_sql: str = response.content.strip()

        # Strip markdown code fences if the LLM added them despite instructions
        if generated_sql.startswith("```"):
            lines = generated_sql.split("\n")
            lines = [ln for ln in lines if not ln.strip().startswith("```")]
            generated_sql = "\n".join(lines).strip()

    except Exception as exc:
        logger.error("Analyst LLM call failed: %s", exc)
        generated_sql = ""

    logger.info("Analyst: Generated SQL — %s", generated_sql)
    return {"generated_sql": generated_sql}
