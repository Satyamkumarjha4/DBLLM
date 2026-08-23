"""
tools/analyst_read_tools.py — AST SQL Validation & Real Execution (READ Operations)

Contains:
  • validate_sql_syntax  — AST-level safety gate using sqlglot.
  • execute_sql_query    — Real SQLAlchemy execution against a live database.

Phase 5 refactor (Task 4):
  • Replaced brittle string-splitting validation with sqlglot.parse().
  • The validator walks the full AST to detect mutation tokens at any nesting
    depth: DROP, DELETE, UPDATE, INSERT, ALTER, CREATE, TRUNCATE, EXECUTE.
  • Any query that fails to parse OR contains mutation nodes is rejected.
"""

from __future__ import annotations

import logging
from typing import Any

import sqlglot
import sqlglot.expressions as exp
from sqlalchemy import create_engine, text

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Mutation AST node types — any of these in the parse tree = REJECT
# ─────────────────────────────────────────────────────────────────────────────
_MUTATION_EXPRESSION_TYPES: tuple[type[exp.Expression], ...] = (
    exp.Drop,
    exp.Delete,
    exp.Update,
    exp.Insert,
    exp.Alter,          # covers ALTER TABLE, ALTER COLUMN, etc.
    exp.Create,
    exp.TruncateTable,
    exp.Command,        # catches EXECUTE / raw command statements
    exp.Execute,        # explicit EXECUTE statement
    exp.Into,           # CREATE ... SELECT / INSERT ... INTO (sqlglot 30.x)
    exp.Grant,          # GRANT ALL / GRANT operations
)

# ─────────────────────────────────────────────────────────────────────────────
# Dangerous function denylist — functions that can cause Denial-of-Service
# or data leakage even in SELECT queries (sqlglot AST level).
# These are checked via the function name in the AST.
# ─────────────────────────────────────────────────────────────────────────────
_DANGEROUS_FUNCTIONS: tuple[str, ...] = (
    "pg_sleep",
    "pg_read_file",
    "pg_write_file",
    "pg_try_advisory_lock",
    "dblink",
    "pg_cancel_backend",
    "pg_terminate_backend",
)


# ─────────────────────────────────────────────────────────────────────────────
# SQL Validation — AST level
# ─────────────────────────────────────────────────────────────────────────────
def validate_sql_syntax(sql_query: str) -> bool:
    """Validate a SQL query using AST-level analysis via sqlglot.

    Validation steps:
      1. Parse the query with sqlglot.  A parse failure means the SQL is
         syntactically invalid → reject.
      2. Walk the AST and check every expression node against the set of
         known mutation operations.  Any match → reject, regardless of
         nesting depth (e.g. a DROP inside a CTE or subquery is still caught).
      3. Ensure at least one statement was successfully parsed (non-empty input).

    Args:
        sql_query: Raw SQL string to validate.

    Returns:
        ``True`` if the query is syntactically valid AND mutation-free.
        ``False`` otherwise.
    """
    if not sql_query or not sql_query.strip():
        logger.warning("validate_sql_syntax: empty query — rejecting.")
        return False

    # ── Step 1: Parse ──
    try:
        statements = sqlglot.parse(sql_query, error_level=sqlglot.ErrorLevel.RAISE)
    except sqlglot.errors.ParseError as parse_exc:
        logger.warning("validate_sql_syntax: parse error — %s", parse_exc)
        return False

    if not statements:
        logger.warning("validate_sql_syntax: no statements parsed — rejecting.")
        return False

    # ── Step 2: Walk every AST node across all statements ──
    for statement in statements:
        if statement is None:
            continue
        for node in statement.walk():
            if isinstance(node, _MUTATION_EXPRESSION_TYPES):
                logger.warning(
                    "validate_sql_syntax: mutation node detected — %s [%s] — REJECTING.",
                    type(node).__name__,
                    node,
                )
                return False

    # ── Step 2b: Check for dangerous SQL functions (DoS / data leakage) ──
    for statement in statements:
        if statement is None:
            continue
        for node in statement.walk():
            if isinstance(node, exp.Func):
                func_name = (node.name or "").lower()
                if func_name in _DANGEROUS_FUNCTIONS:
                    logger.warning(
                        "validate_sql_syntax: dangerous function detected — %s [%s] — REJECTING.",
                        func_name,
                        node,
                    )
                    return False

    logger.debug("validate_sql_syntax: query passed AST validation.")
    return True


# ─────────────────────────────────────────────────────────────────────────────
# Real SQL Execution
# ─────────────────────────────────────────────────────────────────────────────
def execute_sql_query(sql_query: str, uri: str) -> list[dict[str, Any]]:
    """Execute a SELECT query against a live database and return rows as dicts.

    Uses SQLAlchemy's ``text()`` for safe parameterised execution.
    Wraps the call in a try/except so errors propagate as a dict
    with an ``"error"`` key — the graph catches this gracefully.

    Args:
        sql_query: The raw SQL SELECT statement to execute.
        uri:       SQLAlchemy-compatible connection URI.

    Returns:
        A list of row dicts on success, or a single-element list
        containing ``{"error": "<message>"}`` on failure.
    """
    try:
        engine = create_engine(uri, echo=False)
        with engine.connect() as conn:
            result = conn.execute(text(sql_query))
            rows: list[dict[str, Any]] = [
                dict(row._mapping) for row in result
            ]
        engine.dispose()
        logger.info("execute_sql_query: returned %d rows.", len(rows))
        return rows
    except Exception as exc:
        logger.error("execute_sql_query failed: %s", exc)
        return [{"error": str(exc)}]
