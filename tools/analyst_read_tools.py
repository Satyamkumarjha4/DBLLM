"""
tools/analyst_read_tools.py — SQL Validation & Mock Execution (READ Operations)

Contains:
  • validate_sql_syntax  — Mock safety-gate (blocks DROP/DELETE/UPDATE)
  • execute_mock_query   — Returns a dummy result set for testing

Migrated from tools/db_tools.py during Phase 3 directory flattening.
"""

from typing import Any


# ─────────────────────────────────────────────────────────────────────
# Mock Validation & Execution Tools
# ─────────────────────────────────────────────────────────────────────
_DANGEROUS_KEYWORDS: set[str] = {"DROP", "DELETE", "UPDATE"}


def validate_sql_syntax(sql_query: str) -> bool:
    """Validate a SQL query for dangerous operations.

    Returns False (invalid) if the query contains DROP, DELETE, or UPDATE.
    Returns True (valid) otherwise.

    Note:
        This is a simplified mock validator for Phase 2/3.
        Phase 4+ will layer a proper SQL parser on top.
    """
    tokens: list[str] = sql_query.upper().split()
    return not any(token in _DANGEROUS_KEYWORDS for token in tokens)


def execute_mock_query(sql_query: str, mock_results: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Execute a mock query and return the provided mock results.

    If mock_results is provided (from the scenario), returns those directly.
    Otherwise falls back to a single-row dummy result.

    This will be replaced with real SQLAlchemy execution in Phase 4.
    """
    if mock_results is not None:
        return mock_results
    return [{"mock_row": 1}]
