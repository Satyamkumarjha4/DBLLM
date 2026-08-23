"""
tools/analyst_update_tools.py — UPDATE Operation Tools (Phase W3)

Implements:
  • build_update_sql          — Deterministic parameterized UPDATE builder.
  • validate_update_has_where — AST check ensuring UPDATE has a WHERE clause.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def build_update_sql(
    table: str,
    set_columns: list[str],
    where_column: str,
) -> str:
    """Build a parameterized UPDATE statement.

    All parameters use ``:param`` placeholders for SQLAlchemy ``text()``.
    The WHERE column placeholder is prefixed with ``where_`` to avoid
    collision with the SET column placeholders.

    Example output:
        UPDATE "Student" SET "grade"=:grade WHERE "student_id"=:where_student_id

    Args:
        table:        Target table name.
        set_columns:  Columns to be updated (SET clause).
        where_column: Column used in the WHERE condition.

    Returns:
        Parameterized UPDATE SQL string.
    """
    set_clause = ", ".join(f'"{c}"=:{c}' for c in set_columns)
    where_placeholder = f"where_{where_column}"
    return (
        f'UPDATE "{table}" '
        f"SET {set_clause} "
        f'WHERE "{where_column}"=:{where_placeholder}'
    )


def validate_update_has_where(sql_query: str) -> bool:
    """AST-level check: UPDATE must contain a WHERE clause.

    Rejects unbounded UPDATE statements (UPDATE without WHERE) which could
    accidentally modify every row in a table.

    Args:
        sql_query: The raw SQL UPDATE string.

    Returns:
        True if the UPDATE contains a WHERE clause, False otherwise.
    """
    import sqlglot
    import sqlglot.expressions as exp

    if not sql_query or not sql_query.strip():
        return False
    try:
        statements = sqlglot.parse(sql_query, error_level=sqlglot.ErrorLevel.RAISE)
    except sqlglot.errors.ParseError as e:
        logger.warning("validate_update_has_where: parse error — %s", e)
        return False

    for stmt in statements:
        if stmt is None:
            continue
        if isinstance(stmt, exp.Update):
            # An Update node must have a `where` attribute that is not None
            if stmt.args.get("where") is None:
                logger.warning("validate_update_has_where: UPDATE without WHERE detected — rejecting.")
                return False
    return True


def execute_update_query(sql_query: str, uri: str) -> dict[str, Any]:
    """Execute a validated UPDATE query against the database.

    Thin wrapper around execute_write_statement for backward compatibility.
    """
    from tools.analyst_create_tools import execute_write_statement

    return execute_write_statement(sql_query, {}, uri)
