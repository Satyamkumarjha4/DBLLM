"""
core/nodes/write_form_builder.py — Write Form Builder Node (Phase W2)

Runs after the Planner node on the WRITE path.
Uses an LLM to produce a structured ``write_form_spec`` dict that describes:
  • The target table and operation type (insert / update).
  • Per-column field specs: type, nullable, PK, auto-increment, FK references.
  • Pre-filled values extracted from the user's natural-language query.
  • For UPDATE: a WHERE clause identifying which row to update.

The ``write_form_spec`` is stored in state (and picked up by st.session_state
in the UI) so the Streamlit layer can render the form without re-invoking the
full LangGraph pipeline.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from langchain_core.messages import HumanMessage

from config.llm_config import get_llm_client
from core.prompts.write_form_builder_prompts import WRITE_FORM_BUILDER_PROMPT
from models.state import GraphState

logger = logging.getLogger(__name__)


def _extract_json_from_response(raw: str) -> str:
    """Strip markdown fences and think tags, returning clean JSON text."""
    text = raw.strip()
    # Remove <think>…</think> tags from reasoning models
    text = re.sub(r"<think>[\s\S]*?</think>", "", text).strip()
    # Strip ```json … ``` or ``` … ``` fences
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()
    return text


def _build_fallback_form_spec(
    target_table: str,
    schema: dict[str, Any],
    operation: str = "insert",
) -> dict[str, Any]:
    """Build a minimal form spec from the raw schema without LLM."""
    table_info = schema.get(target_table, {})
    columns = table_info.get("columns", [])
    primary_keys = set(table_info.get("primary_keys", []))
    fk_map: dict[str, dict] = {
        fk["column"]: fk for fk in table_info.get("foreign_keys", [])
    }

    fields = []
    for col in columns:
        col_name: str = col["name"]
        col_type: str = col.get("type", "VARCHAR")
        is_pk = col_name in primary_keys
        auto_inc = col.get("autoincrement", False)
        fk_info = fk_map.get(col_name)
        fk_spec = None
        if fk_info:
            fk_spec = {
                "referred_table": fk_info["referred_table"],
                "referred_column": fk_info["referred_column"],
                "display_column": None,
            }
        fields.append(
            {
                "column": col_name,
                "type": col_type,
                "nullable": col.get("nullable", True),
                "is_primary_key": is_pk,
                "auto_increment": auto_inc,
                "hidden": is_pk and auto_inc,
                "fk": fk_spec,
                "prefilled_value": None,
                "label": col_name.replace("_", " ").title(),
            }
        )

    return {
        "operation": operation,
        "target_table": target_table,
        "where_clause": None,
        "fields": fields,
    }


def write_form_builder_node(state: GraphState) -> dict[str, Any]:
    """Write Form Builder: produce a structured form spec for the write UI.

    Receives the planner's target table(s) and the full schema context.
    Uses the analyst LLM persona to extract pre-fill values and FK specs.

    Falls back to a schema-derived form spec if the LLM call fails.

    Returns:
        State update containing write_form_spec (dict) and write_pending=True.
    """
    logger.info("Executing Write Form Builder Node...")

    user_query: str = state.get("user_query", "")
    full_schema: dict[str, Any] = state.get("db_schema_context", {})
    planner: dict[str, Any] = state.get("planner_output", {})
    table_names: list[str] = planner.get("table_names", [])

    # ── Determine the primary target table (first from planner) ──
    target_table: str = table_names[0] if table_names else (list(full_schema.keys())[0] if full_schema else "")
    if not target_table:
        logger.error("Write Form Builder: no target table identified.")
        return {
            "write_form_spec": {},
            "write_pending": False,
            "error": "Could not identify the target table for the write operation.",
        }

    # ── Build relevant schema snippet (target table + all tables it FKs into) ──
    relevant_schema: dict[str, Any] = {}
    if target_table in full_schema:
        relevant_schema[target_table] = full_schema[target_table]
        # Also include referred tables so the LLM can pick display columns
        for fk in full_schema[target_table].get("foreign_keys", []):
            ref_tbl = fk.get("referred_table", "")
            if ref_tbl and ref_tbl in full_schema:
                relevant_schema[ref_tbl] = full_schema[ref_tbl]

    prompt_text: str = WRITE_FORM_BUILDER_PROMPT.format(
        schema_context=json.dumps(relevant_schema, indent=2, default=str),
        planner_output=json.dumps(planner, indent=2),
        user_query=user_query,
    )

    llm, fallback_engaged = get_llm_client(persona="analyst")

    form_spec: dict[str, Any] = {}
    try:
        response = llm.invoke([HumanMessage(content=prompt_text)])
        raw_output: str = response.content.strip()
        clean_json: str = _extract_json_from_response(raw_output)
        form_spec = json.loads(clean_json)
        logger.info(
            "Write Form Builder: spec built for table '%s' (%d fields).",
            form_spec.get("target_table"),
            len(form_spec.get("fields", [])),
        )
    except Exception as exc:
        logger.warning(
            "Write Form Builder LLM call/parse failed (%s) — using fallback schema spec.",
            exc,
        )
        # Infer operation from query keywords
        q_lower = user_query.lower()
        operation = "update" if any(k in q_lower for k in ("update", "modify", "change", "edit", "set")) else "insert"
        form_spec = _build_fallback_form_spec(target_table, full_schema, operation)

    # ── Ensure write_operation_type is extracted from the spec ──
    write_op: str = form_spec.get("operation", "insert")

    return {
        "write_form_spec": form_spec,
        "write_pending": True,
        "write_operation_type": write_op,
        "fallback_engaged": fallback_engaged,
    }
