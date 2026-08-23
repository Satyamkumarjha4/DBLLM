"""
core/nodes/write_executor.py — Write Executor Node (Phase W3)

Deterministically builds a parameterized INSERT or UPDATE SQL statement
from the validated form_spec + user-provided form_values, then executes it
within a SQLAlchemy transaction.

No LLM is involved — all SQL is constructed from allowlisted column names
and parameterized values, preventing any injection risk.
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import HumanMessage

from config.llm_config import get_llm_client
from models.state import GraphState
from tools.analyst_create_tools import build_insert_sql, execute_write_statement
from tools.analyst_update_tools import build_update_sql

logger = logging.getLogger(__name__)

_WRITE_SUCCESS_PROMPT = (
    "A database write operation completed successfully.\n"
    "Operation: {operation}\n"
    "Table: {table}\n"
    "Rows affected: {rows_affected}\n"
    "User's original request: {user_query}\n\n"
    "Write a short, friendly 1-2 sentence confirmation message in markdown. "
    "Use an appropriate emoji. Be conversational and positive."
)


def write_executor_node(state: GraphState) -> dict[str, Any]:
    """Write Executor: build and run the final parameterized SQL from form values.

    Reads ``write_form_spec`` and ``write_form_values`` from state.
    Constructs the appropriate INSERT or UPDATE SQL using only the allowlisted
    column names from the form spec (prevents injection from user form input).
    Executes within a transaction and calls the Speaker LLM for a success message.

    Returns:
        State update with rows_affected, final_response, and scenario_type.
    """
    logger.info("Executing Write Executor Node...")

    form_spec: dict[str, Any] = state.get("write_form_spec", {})
    form_values: dict[str, Any] = state.get("write_form_values", {})
    uri: str = state.get("connection_uri", "")
    user_query: str = state.get("user_query", "")

    if not uri:
        return {
            "error": "No database connection URI found. Please reconnect.",
            "scenario_type": "write",
        }

    operation: str = form_spec.get("operation", "insert")
    target_table: str = form_spec.get("target_table", "")
    fields: list[dict] = form_spec.get("fields", [])
    where_clause: dict | None = form_spec.get("where_clause")

    # ── Build column/param lists from the form spec (allowlist only) ──
    # Exclude hidden columns (auto-PK) and empty optional values
    visible_fields = [f for f in fields if not f.get("hidden", False)]

    if operation == "insert":
        # Collect all visible columns that have a value
        insert_columns: list[str] = []
        insert_params: dict[str, Any] = {}
        for field in visible_fields:
            col = field["column"]
            val = form_values.get(col)
            if val is not None and val != "":
                insert_columns.append(col)
                insert_params[col] = val
            elif not field.get("nullable", True):
                # Required field is missing — return an error
                return {
                    "error": f"Required field '{field['label']}' is missing a value.",
                    "scenario_type": "write",
                }

        if not insert_columns:
            return {
                "error": "No values were provided for the insert operation.",
                "scenario_type": "write",
            }

        sql = build_insert_sql(target_table, insert_columns)
        params = insert_params

    else:  # update
        if not where_clause:
            return {
                "error": "UPDATE requires a WHERE condition. Could not determine which row to update.",
                "scenario_type": "write",
            }

        where_col = where_clause.get("column", "")
        where_val = where_clause.get("value")

        # SET columns: everything except the WHERE column and hidden fields
        set_columns: list[str] = []
        set_params: dict[str, Any] = {}
        for field in visible_fields:
            col = field["column"]
            if col == where_col:
                continue
            val = form_values.get(col)
            if val is not None and val != "":
                set_columns.append(col)
                set_params[col] = val

        if not set_columns:
            return {
                "error": "No values provided to update.",
                "scenario_type": "write",
            }

        sql = build_update_sql(target_table, set_columns, where_col)
        params = {**set_params, f"where_{where_col}": where_val}

    logger.info("Write Executor: executing SQL — %s | params keys: %s", sql, list(params.keys()))

    result = execute_write_statement(sql, params, uri)

    if "error" in result:
        return {
            "error": f"Write operation failed: {result['error']}",
            "scenario_type": "write",
        }

    rows_affected: int = result.get("rows_affected", 0)
    logger.info("Write Executor: %d row(s) affected.", rows_affected)

    # ── Generate a friendly success message via LLM ──
    try:
        llm, _ = get_llm_client(persona="speaker")
        prompt_text = _WRITE_SUCCESS_PROMPT.format(
            operation=operation.upper(),
            table=target_table,
            rows_affected=rows_affected,
            user_query=user_query,
        )
        response = llm.invoke([HumanMessage(content=prompt_text)])
        final_response: str = response.content.strip()
    except Exception as exc:
        logger.warning("Write Executor: speaker LLM failed (%s) — using generic message.", exc)
        verb = "added" if operation == "insert" else "updated"
        final_response = (
            f"✅ Successfully {verb} {rows_affected} record(s) in **{target_table}**!"
        )

    return {
        "rows_affected": rows_affected,
        "final_response": final_response,
        "scenario_type": "write_success",
        "write_pending": False,
    }
