"""
core/graph.py — LangGraph Pipeline Assembly (Phase W — Write Operations)

Two parallel paths after the Guardrail + Intent Classifier gate:

  READ path:
    START ─▸ guardrail ─▸ intent_classifier ─▸ planner ─▸ analyst
          ─▸ validator ─┬─▸ executor ─▸ speaker ─▸ END
                        └── (invalid SQL) ─▸ speaker ─▸ END

  WRITE path:
    START ─▸ guardrail ─▸ intent_classifier ─▸ planner ─▸ write_form_builder ─▸ END
         (Streamlit UI renders form → user submits → write_executor called directly)

  BLOCKED / OUT-OF-SCOPE:
    START ─▸ guardrail ─▸ [speaker] ─▸ END
    START ─▸ guardrail ─▸ intent_classifier ─▸ [speaker] ─▸ END

Routing gates:
  1. _guardrail_router      : is_in_scope → planner | speaker
                              NOTE: now routes to intent_classifier instead of planner
  2. _intent_router         : query_intent → planner (read) | planner (write) | speaker (blocked)
  3. _post_planner_router   : query_intent → analyst (read) | write_form_builder (write)
  4. _validation_router     : is_sql_valid → executor | speaker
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
    intent_classifier_node,
    write_form_builder_node,
    write_executor_node,
)


# ─────────────────────────────────────────────────────────────────────────────
# Router functions
# ─────────────────────────────────────────────────────────────────────────────
def _guardrail_router(state: GraphState) -> str:
    """Route after the Guardrail node.

    Out-of-scope queries skip directly to the Speaker.
    In-scope queries proceed to the Intent Classifier.
    """
    if state.get("is_in_scope", True):
        return "intent_classifier"
    return "speaker"


def _intent_router(state: GraphState) -> str:
    """Route after the Intent Classifier.

    BLOCKED  → speaker (pre-set rejection final_response)
    WRITE    → planner (to identify target table, then branches to write_form_builder)
    READ     → planner (standard SELECT path)
    """
    intent = state.get("query_intent", "read")
    if intent == "blocked":
        return "speaker"
    # Both READ and WRITE start at the planner — post-planner router differentiates them
    return "planner"


def _post_planner_router(state: GraphState) -> str:
    """Route after the Planner node.

    WRITE intent → write_form_builder (produces form spec for UI)
    READ  intent → analyst (generates SELECT SQL)
    """
    if state.get("query_intent") == "write":
        return "write_form_builder"
    return "analyst"


def _validation_router(state: GraphState) -> str:
    """Route after the Validator node (READ path only).

    Valid SQL   → executor
    Invalid SQL → speaker (error message)
    """
    if state.get("is_sql_valid", False):
        return "executor"
    return "speaker"


# ─────────────────────────────────────────────────────────────────────────────
# Graph assembly
# ─────────────────────────────────────────────────────────────────────────────
def build_graph() -> StateGraph:
    """Construct and return the compiled LangGraph application.

    Returns:
        A compiled StateGraph ready for invocation via ``app.invoke(...)``.
    """
    workflow: StateGraph = StateGraph(GraphState)

    # ── Register Nodes ──
    workflow.add_node("guardrail", guardrail_node)
    workflow.add_node("intent_classifier", intent_classifier_node)
    workflow.add_node("planner", planner_node)
    workflow.add_node("analyst", analyst_node)
    workflow.add_node("validator", validate_node)
    workflow.add_node("executor", execute_node)
    workflow.add_node("speaker", speaker_node)
    workflow.add_node("write_form_builder", write_form_builder_node)
    workflow.add_node("write_executor", write_executor_node)

    # ── Entry Edge ──
    workflow.add_edge(START, "guardrail")

    # ── Gate 1: Guardrail → Intent Classifier | Speaker ──
    workflow.add_conditional_edges(
        source="guardrail",
        path=_guardrail_router,
        path_map={
            "intent_classifier": "intent_classifier",
            "speaker": "speaker",
        },
    )

    # ── Gate 2: Intent Classifier → Planner | Speaker (blocked) ──
    workflow.add_conditional_edges(
        source="intent_classifier",
        path=_intent_router,
        path_map={
            "planner": "planner",
            "speaker": "speaker",
        },
    )

    # ── Gate 3: Planner → Analyst (read) | Write Form Builder (write) ──
    workflow.add_conditional_edges(
        source="planner",
        path=_post_planner_router,
        path_map={
            "analyst": "analyst",
            "write_form_builder": "write_form_builder",
        },
    )

    # ── READ path: analyst → validator → executor | speaker ──
    workflow.add_edge("analyst", "validator")
    workflow.add_conditional_edges(
        source="validator",
        path=_validation_router,
        path_map={
            "executor": "executor",
            "speaker": "speaker",
        },
    )
    workflow.add_edge("executor", "speaker")

    # ── WRITE path: write_form_builder → END (UI takes over) ──
    # write_form_builder sets write_pending=True; Streamlit renders the form.
    # write_executor is called directly from the UI (not via graph.invoke).
    workflow.add_edge("write_form_builder", END)

    # ── Terminal edges ──
    workflow.add_edge("speaker", END)
    workflow.add_edge("write_executor", END)

    return workflow.compile()


# ── Module-level compiled graph instance ──
app = build_graph()
