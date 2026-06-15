"""
tools/planner_tools.py — Planner Utility Tools

Placeholder for future planner-specific utilities such as schema summarization,
table relevance scoring, and prompt template helpers.

Created during Phase 3 directory flattening.
"""

from typing import Any


def summarize_schema_for_planner(schema: dict[str, Any]) -> str:
    """Summarize the database schema into a compact string for the planner LLM.

    # TODO: Phase 4 — Implement actual schema summarization logic.
    """
    pass  # noqa: PIE790


def score_table_relevance(query: str, table_name: str, table_info: dict[str, Any]) -> float:
    """Score how relevant a table is to the user's query.

    # TODO: Phase 5 — Implement embedding-based relevance scoring.
    """
    pass  # noqa: PIE790
