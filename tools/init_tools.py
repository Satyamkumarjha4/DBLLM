"""
tools/init_tools.py — Database Schema Extraction

Contains the REAL SQLAlchemy-based schema introspection tool that produces
a rich schema dictionary used as context for the LLM planner.

Migrated from tools/db_tools.py during Phase 3 directory flattening.
"""

import logging
from typing import Any

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────
# Binary-type detection set (covers SQLite, PostgreSQL, MySQL dialects)
# ─────────────────────────────────────────────────────────────────────
_BINARY_TYPE_NAMES: set[str] = {
    "BLOB",
    "BYTEA",
    "BINARY",
    "VARBINARY",
    "LONGBLOB",
    "MEDIUMBLOB",
    "TINYBLOB",
    "RAW",        # Oracle
    "IMAGE",      # Legacy SQL Server
}


def _is_binary_column(col_type_str: str) -> bool:
    """Return True if the column's type string indicates binary data."""
    return col_type_str.upper().split("(")[0].strip() in _BINARY_TYPE_NAMES


def _sanitize_row(
    row: dict[str, Any],
    binary_columns: set[str],
) -> dict[str, Any]:
    """Replace binary field values with a placeholder string."""
    return {
        col: "<Binary Data>" if col in binary_columns else val
        for col, val in row.items()
    }


def _fetch_sample_rows(
    engine: Engine,
    table_name: str,
    binary_columns: set[str],
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Fetch `limit` sample rows from a table, sanitizing binary fields.

    Gracefully returns an empty list if the table is inaccessible
    (e.g. insufficient permissions, table lock, corruption).
    """
    try:
        with engine.connect() as conn:
            # Use dialect-aware quoting to prevent SQL injection via table names
            safe_table: str = conn.dialect.identifier_preparer.quote(table_name)
            result = conn.execute(
                text(f"SELECT * FROM {safe_table} LIMIT :limit"),  # noqa: S608
                {"limit": limit},
            )
            rows: list[dict[str, Any]] = [
                _sanitize_row(dict(row._mapping), binary_columns)
                for row in result
            ]
        return rows
    except Exception as exc:
        logger.warning("Skipping sample rows for '%s': %s", table_name, exc)
        return []


# ─────────────────────────────────────────────────────────────────────
# Real Schema Extraction
# ─────────────────────────────────────────────────────────────────────
def extract_database_schema(uri: str) -> dict[str, Any]:
    """Introspect a live database and return a rich schema dictionary.

    For each table the output contains:
      • columns        — name, type, nullable, autoincrement
      • primary_keys   — list of PK column names
      • foreign_keys   — list of {column, referred_table, referred_column}
      • sample_rows    — up to 3 rows (binary values replaced with <Binary Data>)
      • description    — placeholder one-liner (to be replaced by LLM in Phase 4)

    Args:
        uri: SQLAlchemy-compatible database URI
             (e.g. "sqlite:///school.db", "postgresql://user:pass@host/db").

    Returns:
        A dictionary keyed by table name with the structure described above.
    """
    engine: Engine = create_engine(uri, echo=False)
    inspector = inspect(engine)

    schema: dict[str, Any] = {}

    for table_name in inspector.get_table_names():
        # ── Columns ──
        columns: list[dict[str, Any]] = []
        binary_columns: set[str] = set()

        for col in inspector.get_columns(table_name):
            col_type_str: str = str(col["type"])

            columns.append({
                "name": col["name"],
                "type": col_type_str,
                "nullable": col.get("nullable", True),
                "autoincrement": col.get("autoincrement", False),
            })

            if _is_binary_column(col_type_str):
                binary_columns.add(col["name"])

        # ── Primary Keys ──
        pk_constraint = inspector.get_pk_constraint(table_name)
        primary_keys: list[str] = pk_constraint.get("constrained_columns", [])

        # ── Foreign Keys ──
        foreign_keys: list[dict[str, str]] = []
        for fk in inspector.get_foreign_keys(table_name):
            for local_col, referred_col in zip(
                fk["constrained_columns"],
                fk["referred_columns"],
                strict=True,
            ):
                foreign_keys.append({
                    "column": local_col,
                    "referred_table": fk["referred_table"],
                    "referred_column": referred_col,
                })

        # ── Sample Rows ──
        sample_rows = _fetch_sample_rows(engine, table_name, binary_columns)

        # ── Assemble ──
        schema[table_name] = {
            "columns": columns,
            "primary_keys": primary_keys,
            "foreign_keys": foreign_keys,
            "sample_rows": sample_rows,
            "description": "Lorem Ipsum one-liner placeholder",  # Phase 4: LLM-generated
        }

    engine.dispose()
    return schema
