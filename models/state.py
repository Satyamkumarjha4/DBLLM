"""
models/state.py — LangGraph State Definition (Phase 5 Refactor)

Defines the TypedDict that represents the shared state flowing through
every node in the Text-to-SQL LangGraph pipeline.

Phase 5 additions:
  • ``schema_summary`` — compact, one-liner description of all tables.
    Injected into Guardrail and Planner nodes to avoid token overflow.
  • ``db_schema_context`` — full schema (columns, types, sample rows).
    Injected into the Analyst ONLY for the tables the Planner identified.
"""

from typing import Any, NotRequired, TypedDict


class GraphState(TypedDict):
    """Shared state for the DBLLM LangGraph pipeline.

    Each node reads from and writes to specific keys in this state dict.
    LangGraph manages the merging of partial updates returned by each node.

    Fields marked ``NotRequired`` are populated during pipeline execution and
    need not be present when the graph is first invoked.

    Attributes:
        user_query:        The original natural-language question from the user.
        db_schema_context: Full extracted database schema (tables, columns,
                           types, keys, sample rows, descriptions).
        schema_summary:    Lightweight, one-liner summary of the schema.
                           Used by Guardrail and Planner to avoid token overflow.
        connection_uri:    SQLAlchemy connection URI for the connected database.
        is_in_scope:       Result of the guardrail gate (True = DB-related query).
        scenario_type:     Type of scenario detected by guardrail (normal, table,
                           chart, out_of_scope).
        planner_output:    Output from the Planner node — relevant tables,
                           reasoning, and optional join clauses.
        generated_sql:     The SQL query produced by the Analyst node.
        is_sql_valid:      Result of the validation gate (True = safe to execute).
        db_results:        Rows returned from executing the SQL query.
        chart_config:      Bar-chart axes chosen for chart rendering
                           (``{"x": col, "y": col}``) — set by the Executor
                           when scenario_type is "chart".
        final_response:    Human-readable answer produced by the Speaker node.
        error:             Error message propagated through the pipeline, if any.
    """

    # ── Required at invocation ──
    user_query: str
    db_schema_context: dict[str, Any]
    schema_summary: str               # lightweight context for guardrail/planner
    connection_uri: str

    # ── Populated during pipeline execution ──
    is_in_scope: NotRequired[bool]
    scenario_type: NotRequired[str]
    planner_output: NotRequired[dict[str, Any]]
    generated_sql: NotRequired[str]
    is_sql_valid: NotRequired[bool]
    db_results: NotRequired[list[dict[str, Any]]]
    chart_config: NotRequired[dict[str, Any]]
    final_response: NotRequired[str]
    error: NotRequired[str]
    fallback_engaged: NotRequired[bool]  # True if any node engaged a fallback model

    # ── Write operation fields (Phase W1) ──
    query_intent: NotRequired[str]              # "read" | "write"
    write_operation_type: NotRequired[str]      # "insert" | "update"
    write_form_spec: NotRequired[dict[str, Any]]  # structured form spec from Write Form Builder
    write_pending: NotRequired[bool]            # True = form rendered, awaiting user submit
    write_form_values: NotRequired[dict[str, Any]]  # collected form values after user submits
    rows_affected: NotRequired[int]             # rows changed after write execution
