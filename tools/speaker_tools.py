"""
tools/speaker_tools.py — Result Rendering Utilities (D5 fix)

Deterministic, LLM-free helpers that classify the *shape* of query results
for the chat UI:

  • detect_visualization_type — decides whether a result should render as
    a markdown-only answer ("normal"), a dataframe ("table"), or a bar
    chart ("chart").
  • pick_chart_axes           — chooses which columns to plot (generalised;
    no hardcoded column names).

Used by the Executor node after a successful query execution.
"""

from __future__ import annotations

from typing import Any

# Query substrings that signal the user explicitly wants a visual
_CHART_HINT_WORDS: tuple[str, ...] = (
    "chart", "plot", "graph", "visual", "trend", "distribution",
)

# Bar charts become unreadable beyond this many rows — render a table instead
_MAX_CHART_ROWS: int = 30


def _column_kind(values: list[Any]) -> str:
    """Classify a column's values as ``"numeric"`` or ``"categorical"``.

    ``None`` values (e.g. from LEFT JOIN gaps) are ignored when deciding.
    Booleans count as categorical — charting them as numbers is misleading.
    An all-NULL column is treated as categorical (dead weight either way).
    """
    non_none = [v for v in values if v is not None]
    if not non_none:
        return "categorical"
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in non_none):
        return "numeric"
    return "categorical"


def pick_chart_axes(db_results: list[dict[str, Any]]) -> dict[str, str] | None:
    """Pick ``{"x": col, "y": col}`` for a bar chart from the result shape.

    Heuristic: y is the first numeric column; x is the first categorical
    column, falling back to the first non-y column (e.g. numeric ids).
    Returns ``None`` when no sensible pair exists.
    """
    if not db_results:
        return None

    columns: list[str] = list(db_results[0].keys())
    if len(columns) < 2:
        return None

    kinds: dict[str, str] = {
        col: _column_kind([row.get(col) for row in db_results]) for col in columns
    }
    numeric_cols: list[str] = [c for c, k in kinds.items() if k == "numeric"]
    label_cols: list[str] = [c for c, k in kinds.items() if k == "categorical"]

    if not numeric_cols:
        return None

    y: str = numeric_cols[-1]
    x: str | None = label_cols[0] if label_cols else None
    if x is None:
        candidates: list[str] = [c for c in columns if c != y]
        x = candidates[0] if candidates else None
    if x is None or x == y:
        return None

    return {"x": x, "y": y}


def detect_visualization_type(query: str, db_results: list[dict[str, Any]]) -> str:
    """Decide how a successful result set should be rendered.

    Rules (deterministic):
      • No rows, or a single-cell result  → ``"normal"`` (prose is enough).
      • Chartable shape:
          - 2–``_MAX_CHART_ROWS`` rows, AND
          - a classic grouped-aggregate shape (exactly one label column +
            one numeric column), OR the query explicitly asks for a visual
            (chart/plot/graph/trend/…) and a label column exists
        → ``"chart"``.
      • Everything else with data → ``"table"``.

    Args:
        query:      The original user question (used for chart intent only).
        db_results: Rows returned by the executor.

    Returns:
        One of ``"normal"``, ``"table"``, ``"chart"``.
    """
    if not db_results:
        return "normal"

    columns: list[str] = list(db_results[0].keys())
    if not columns:
        return "normal"
    if len(db_results) == 1 and len(columns) == 1:
        return "normal"

    axes: dict[str, str] | None = pick_chart_axes(db_results)
    if axes is None or not (2 <= len(db_results) <= _MAX_CHART_ROWS):
        return "table"

    kinds: dict[str, str] = {
        col: _column_kind([row.get(col) for row in db_results]) for col in columns
    }
    numeric_cols: list[str] = [c for c, k in kinds.items() if k == "numeric"]
    label_cols: list[str] = [c for c, k in kinds.items() if k == "categorical"]

    # Classic "count per category" aggregate — chart even without keywords
    if len(columns) == 2 and label_cols and numeric_cols:
        return "chart"

    query_lower: str = query.lower()
    if any(word in query_lower for word in _CHART_HINT_WORDS) and label_cols:
        return "chart"

    return "table"
