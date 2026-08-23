"""
tools/analyst_create_tools.py — INSERT Operation Tools (Phase W2)

Implements:
  • fetch_fk_options      — Live DB lookup for FK dropdown population.
  • build_insert_sql      — Deterministic parameterized INSERT builder.
  • execute_write_statement — Transactional INSERT / UPDATE executor.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import create_engine, text

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# FK Options Fetcher — populates FK dropdowns in the write form
# ─────────────────────────────────────────────────────────────────────────────
def fetch_fk_options(
    referred_table: str,
    referred_column: str,
    display_column: str | None,
    uri: str,
    limit: int = 200,
) -> list[dict[str, Any]]:
    """Fetch distinct values from a referenced table for FK dropdown population.

    Queries the live database for the PK + display column of the referred table
    so the UI can show human-readable labels (e.g. "Engineering (ID: 1)").

    Args:
        referred_table:  The table being referenced by the FK.
        referred_column: The PK column in the referred table.
        display_column:  The human-readable column to show in the dropdown.
                         Falls back to referred_column if None or not found.
        uri:             SQLAlchemy-compatible database URI.
        limit:           Maximum number of options to fetch.

    Returns:
        List of {"value": pk_value, "label": display_string} dicts,
        or an empty list on failure.
    """
    try:
        engine = create_engine(uri, echo=False)
        with engine.connect() as conn:
            # Use the same display_column as the referred_column if not provided
            disp = display_column or referred_column

            if disp != referred_column:
                sql = text(
                    f'SELECT "{referred_column}", "{disp}" '  # noqa: S608
                    f'FROM "{referred_table}" '
                    f'ORDER BY "{disp}" '
                    f"LIMIT :limit"
                )
            else:
                sql = text(
                    f'SELECT "{referred_column}" '  # noqa: S608
                    f'FROM "{referred_table}" '
                    f'ORDER BY "{referred_column}" '
                    f"LIMIT :limit"
                )

            result = conn.execute(sql, {"limit": limit})
            rows = [dict(row._mapping) for row in result]

        engine.dispose()

        options: list[dict[str, Any]] = []
        for row in rows:
            pk_val = row[referred_column]
            if disp != referred_column and disp in row:
                label = f"{row[disp]} (ID: {pk_val})"
            else:
                label = str(pk_val)
            options.append({"value": pk_val, "label": label})

        logger.info(
            "fetch_fk_options: fetched %d options from '%s'.'%s'.",
            len(options),
            referred_table,
            referred_column,
        )
        return options

    except Exception as exc:
        logger.error(
            "fetch_fk_options: failed for table '%s' column '%s': %s",
            referred_table,
            referred_column,
            exc,
        )
        return []


# ─────────────────────────────────────────────────────────────────────────────
# Current Row Fetcher — pre-populates UPDATE forms with live DB values
# ─────────────────────────────────────────────────────────────────────────────
def fetch_current_row(
    table: str,
    where_column: str,
    where_value: Any,
    uri: str,
) -> dict[str, Any]:
    """Fetch the existing row that an UPDATE will modify.

    Runs ``SELECT * FROM "{table}" WHERE "{where_column}" = :val LIMIT 1``
    against the live database and returns the row as a plain dict.

    Used by the UI to pre-fill every UPDATE form field with the current
    database value so the user can see existing data and only edit what
    they want to change.

    Args:
        table:        Target table name.
        where_column: Column used in the WHERE filter (typically the PK).
        where_value:  The value to match in the WHERE clause.
        uri:          SQLAlchemy-compatible database URI.

    Returns:
        Dict of {column: current_value} for the matched row,
        or an empty dict if no row is found or an error occurs.
    """
    try:
        engine = create_engine(uri, echo=False)
        with engine.connect() as conn:
            sql = text(
                f'SELECT * FROM "{table}" WHERE "{where_column}" = :val LIMIT 1'  # noqa: S608
            )
            result = conn.execute(sql, {"val": where_value})
            row = result.fetchone()
        engine.dispose()

        if row is None:
            logger.warning(
                "fetch_current_row: no row found in '%s' where '%s' = %r.",
                table,
                where_column,
                where_value,
            )
            return {}

        current = dict(row._mapping)
        logger.info(
            "fetch_current_row: fetched row from '%s' (cols: %s).",
            table,
            list(current.keys()),
        )
        return current

    except Exception as exc:
        logger.error(
            "fetch_current_row: failed for table '%s': %s",
            table,
            exc,
        )
        return {}


# ─────────────────────────────────────────────────────────────────────────────
# Parameterized INSERT SQL Builder
# ─────────────────────────────────────────────────────────────────────────────
def build_insert_sql(table: str, columns: list[str]) -> str:
    """Build a parameterized INSERT statement from a table name and column list.

    Uses SQLAlchemy ``text()``-compatible ``:param`` placeholders.
    Example output:
        INSERT INTO "Student" ("name", "grade") VALUES (:name, :grade)

    Args:
        table:   Target table name.
        columns: List of column names to insert into.

    Returns:
        Parameterized INSERT SQL string.
    """
    quoted_cols = ", ".join(f'"{c}"' for c in columns)
    placeholders = ", ".join(f":{c}" for c in columns)
    return f'INSERT INTO "{table}" ({quoted_cols}) VALUES ({placeholders})'


# ─────────────────────────────────────────────────────────────────────────────
# Transactional Write Executor (INSERT + UPDATE)
# ─────────────────────────────────────────────────────────────────────────────
def execute_write_statement(
    sql: str,
    params: dict[str, Any],
    uri: str,
) -> dict[str, Any]:
    """Execute a parameterized INSERT or UPDATE statement within a transaction.

    Uses ``engine.begin()`` which auto-commits on success and auto-rolls back
    on any exception — guaranteeing database consistency.

    Args:
        sql:    Parameterized SQL string (INSERT or UPDATE with ``:param`` placeholders).
        params: Dictionary of bound parameters matching the placeholders.
        uri:    SQLAlchemy-compatible database URI.

    Returns:
        {"rows_affected": int} on success, {"error": str} on failure.
    """
    try:
        engine = create_engine(uri, echo=False)
        with engine.begin() as conn:          # auto-commit on success, rollback on error
            result = conn.execute(text(sql), params)
            rows_affected: int = result.rowcount
        engine.dispose()
        logger.info("execute_write_statement: %d row(s) affected.", rows_affected)
        return {"rows_affected": rows_affected}
    except Exception as exc:
        logger.error("execute_write_statement failed: %s", exc)
        return {"error": str(exc)}


def validate_insert_query(sql_query: str) -> bool:
    """Validate an INSERT query using AST-level analysis via sqlglot.

    Returns True if the query parses and contains at least one INSERT node
    and no forbidden mutation types (DELETE, DROP, etc.).
    """
    import sqlglot
    import sqlglot.expressions as exp

    _BLOCKED = (exp.Drop, exp.Delete, exp.Alter, exp.TruncateTable, exp.Command, exp.Execute, exp.Grant)
    if not sql_query or not sql_query.strip():
        return False
    try:
        statements = sqlglot.parse(sql_query, error_level=sqlglot.ErrorLevel.RAISE)
    except sqlglot.errors.ParseError:
        return False
    if not statements:
        return False
    has_insert = False
    for stmt in statements:
        if stmt is None:
            continue
        for node in stmt.walk():
            if isinstance(node, _BLOCKED):
                logger.warning("validate_insert_query: blocked node %s detected.", type(node).__name__)
                return False
            if isinstance(node, exp.Insert):
                has_insert = True
    return has_insert
