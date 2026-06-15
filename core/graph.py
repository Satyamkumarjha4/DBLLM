"""
core/graph.py — LangGraph Pipeline Assembly (Phase 3)

Assembles the Text-to-SQL pipeline as a directed state graph with
an early guardrail gate:

  START ─▸ guardrail ─┬─▸ planner ─▸ analyst ─▸ validator ─┬─▸ executor ─▸ speaker ─▸ END
                      │                                     │                          ▲
                      │                                     └── (invalid SQL) ─────────┘
                      └── (out-of-scope) ─▸ speaker ─▸ END

The guardrail node acts as the first routing gate:
  • is_in_scope == True  → route to planner
  • is_in_scope == False → route directly to speaker (with rejection message)

The validator node acts as the second routing gate:
  • is_sql_valid == True  → route to executor
  • is_sql_valid == False → route directly to speaker (with error message)
"""

from typing import Any

from langgraph.graph import END, START, StateGraph

from models.state import GraphState
from core.nodes import (
    guardrail_node,
    planner_node,
    analyst_node,
    validate_node,
    execute_node,
    speaker_node,
)


def _guardrail_router(state: GraphState) -> str:
    """Conditional edge: route based on guardrail scope check.

    Args:
        state: Current graph state after the guardrail_node has run.

    Returns:
        The name of the next node to execute.
    """
    if state.get("is_in_scope", True):
        return "planner"
    return "speaker"


def _validation_router(state: GraphState) -> str:
    """Conditional edge: route based on SQL validation result.

    Args:
        state: Current graph state after the validate_node has run.

    Returns:
        The name of the next node to execute.
    """
    if state.get("is_sql_valid", False):
        return "executor"
    return "speaker"


def build_graph() -> StateGraph:
    """Construct and return the compiled LangGraph application.

    Returns:
        A compiled StateGraph ready for invocation via `app.invoke(...)`.
    """
    workflow: StateGraph = StateGraph(GraphState)

    # ── Register Nodes ──
    workflow.add_node("guardrail", guardrail_node)
    workflow.add_node("planner", planner_node)
    workflow.add_node("analyst", analyst_node)
    workflow.add_node("validator", validate_node)
    workflow.add_node("executor", execute_node)
    workflow.add_node("speaker", speaker_node)

    # ── Entry Edge ──
    workflow.add_edge(START, "guardrail")

    # ── Conditional Edge (Guardrail Gate) ──
    workflow.add_conditional_edges(
        source="guardrail",
        path=_guardrail_router,
        path_map={
            "planner": "planner",
            "speaker": "speaker",
        },
    )

    # ── Linear Edges ──
    workflow.add_edge("planner", "analyst")
    workflow.add_edge("analyst", "validator")

    # ── Conditional Edge (Validation Gate) ──
    workflow.add_conditional_edges(
        source="validator",
        path=_validation_router,
        path_map={
            "executor": "executor",
            "speaker": "speaker",
        },
    )

    # ── Post-Execution ──
    workflow.add_edge("executor", "speaker")
    workflow.add_edge("speaker", END)

    return workflow.compile()


# ── Module-level compiled graph instance ──
app = build_graph()
