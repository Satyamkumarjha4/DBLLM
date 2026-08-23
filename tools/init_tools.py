"""
tools/init_tools.py — Database Schema Extraction with Async LLM Descriptions

Contains the SQLAlchemy-based schema introspection tool that produces a rich
schema dictionary used as context for the LLM pipeline.

Phase 5 refactor:
  • LLM description generation is now fully async via ``asyncio.gather``.
  • Batch-processing prevents the N+1 sequential LLM call bottleneck.
  • If an entire batch fails, tables degrade gracefully to placeholder strings.
  • ``schema_summary`` is generated alongside the full schema for lightweight
    context injection in guardrail / planner nodes (Task 3).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import Any, Callable, Optional

from langchain_core.messages import HumanMessage
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine

from config.llm_config import get_llm_client
from config.observability import get_langfuse_handler
from core.prompts.init_prompts import INIT_TABLE_DESCRIPTION_PROMPT

logger = logging.getLogger(__name__)

# How many tables to describe concurrently in a single asyncio.gather batch
_BATCH_SIZE: int = 5


def _mask_connection_uri(uri: str) -> str:
    """Mask password in a database connection URI for safe logging."""
    return re.sub(r":([^:@/]+)@", ":***@", uri)


# ─────────────────────────────────────────────────────────────────────────────
# Binary-type detection set (covers SQLite, PostgreSQL, MySQL dialects)
# ─────────────────────────────────────────────────────────────────────────────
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
    """Fetch ``limit`` sample rows from a table, sanitizing binary fields.

    Gracefully returns an empty list if the table is inaccessible
    (e.g. insufficient permissions, table lock, corruption).
    """
    start_t = time.perf_counter()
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
        elapsed_ms = (time.perf_counter() - start_t) * 1000
        logger.debug(
            "Sample rows fetched for '%s': %d row(s) in %.1fms (binary cols: %s)",
            table_name,
            len(rows),
            elapsed_ms,
            list(binary_columns) if binary_columns else "none",
        )
        return rows
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - start_t) * 1000
        logger.warning(
            "Skipping sample rows for '%s' (failed after %.1fms): %s",
            table_name,
            elapsed_ms,
            exc,
        )
        return []


# ─────────────────────────────────────────────────────────────────────────────
# Async LLM description generation
# ─────────────────────────────────────────────────────────────────────────────
async def _async_generate_table_description(
    table_name: str,
    table_info: dict[str, Any],
) -> str:
    """Async coroutine: ask the LLM to describe a single table.

    Falls back to a generic placeholder string if the LLM call fails —
    the pipeline must never crash due to a description error.
    """
    start_t = time.perf_counter()
    try:
        llm, fallback_engaged = get_llm_client(persona="init")
        handler = get_langfuse_handler()
        callbacks: list = [handler] if handler else []

        prompt_text: str = INIT_TABLE_DESCRIPTION_PROMPT.format(
            table_name=table_name,
            columns=json.dumps([c["name"] for c in table_info.get("columns", [])]),
            primary_keys=json.dumps(table_info.get("primary_keys", [])),
            foreign_keys=json.dumps(table_info.get("foreign_keys", [])),
            sample_rows=json.dumps(table_info.get("sample_rows", [])[:2], default=str),
        )

        # Use ainvoke for true async I/O
        response = await llm.ainvoke(
            [HumanMessage(content=prompt_text)],
            config={"callbacks": callbacks},
        )
        description: str = response.content.strip()
        elapsed_ms = (time.perf_counter() - start_t) * 1000
        logger.info(
            "Generated description for '%s' in %.1fms [fallback=%s]: %s",
            table_name,
            elapsed_ms,
            fallback_engaged,
            description[:80] + ("…" if len(description) > 80 else ""),
        )
        return description

    except Exception as exc:
        elapsed_ms = (time.perf_counter() - start_t) * 1000
        logger.warning(
            "LLM description failed for '%s' after %.1fms: %s",
            table_name,
            elapsed_ms,
            exc,
        )
        return f"Table '{table_name}' — description unavailable."


async def _generate_descriptions_batched(
    tables: list[tuple[str, dict[str, Any]]],
    progress_callback: Optional[Callable[[str], None]] = None,
) -> list[str]:
    """Gather table descriptions in batches to avoid rate-limit exhaustion.

    Tables are processed in chunks of ``_BATCH_SIZE``. If an entire batch
    raises an unexpected exception, all tables in that batch receive a
    placeholder string so the connection flow completes without crashing.

    Args:
        tables: List of ``(table_name, table_info)`` tuples.
        progress_callback: Optional callback for UI / progress notifications.

    Returns:
        List of description strings aligned 1-to-1 with ``tables``.
    """
    descriptions: list[str] = []
    total_tables = len(tables)
    total_batches = (total_tables + _BATCH_SIZE - 1) // _BATCH_SIZE

    logger.info(
        "Starting LLM description generation for %d tables in %d batch(es) (size=%d)",
        total_tables,
        total_batches,
        _BATCH_SIZE,
    )

    for batch_idx, batch_start in enumerate(range(0, total_tables, _BATCH_SIZE), 1):
        batch = tables[batch_start : batch_start + _BATCH_SIZE]
        batch_names = [name for name, _ in batch]
        logger.info(
            "Processing LLM description batch %d/%d (%d tables: %s)",
            batch_idx,
            total_batches,
            len(batch),
            ", ".join(batch_names),
        )
        if progress_callback:
            progress_callback(
                f"🤖 Generating AI descriptions (Batch {batch_idx}/{total_batches}: {', '.join(batch_names)})..."
            )

        batch_start_t = time.perf_counter()
        try:
            batch_results = await asyncio.gather(
                *[
                    _async_generate_table_description(name, info)
                    for name, info in batch
                ],
                return_exceptions=False,
            )
            descriptions.extend(batch_results)
            batch_elapsed = time.perf_counter() - batch_start_t
            logger.info(
                "Batch %d/%d completed in %.2fs",
                batch_idx,
                total_batches,
                batch_elapsed,
            )
        except Exception as batch_exc:
            batch_elapsed = time.perf_counter() - batch_start_t
            logger.error(
                "Batch %d/%d description generation failed after %.2fs: %s — using placeholders.",
                batch_idx,
                total_batches,
                batch_elapsed,
                batch_exc,
            )
            # Degrade gracefully: every table in this batch gets a placeholder
            for name, _ in batch:
                descriptions.append(f"Table '{name}' — description unavailable.")

    return descriptions


def _run_async_descriptions(
    tables: list[tuple[str, dict[str, Any]]],
    progress_callback: Optional[Callable[[str], None]] = None,
) -> list[str]:
    """Bridge between the synchronous ``extract_database_schema`` caller
    and the async description pipeline.

    Reuses an existing event loop if one is already running (Streamlit /
    Jupyter contexts), otherwise creates a new one.
    """
    try:
        loop = asyncio.get_running_loop()
        # We are inside a running event loop (e.g. Streamlit async context).
        # Schedule the coroutine and block until done via a thread executor.
        import concurrent.futures  # noqa: PLC0415

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(
                asyncio.run,
                _generate_descriptions_batched(tables, progress_callback=progress_callback),
            )
            return future.result()
    except RuntimeError:
        # No running event loop — safe to call asyncio.run() directly
        return asyncio.run(
            _generate_descriptions_batched(tables, progress_callback=progress_callback)
        )


# ─────────────────────────────────────────────────────────────────────────────
# Schema summary generator (Task 3)
# ─────────────────────────────────────────────────────────────────────────────
def build_schema_summary(schema: dict[str, Any]) -> str:
    """Generate a lightweight, one-liner schema summary for guardrail / planner.

    Format per table:
        • table_name: <LLM description> | columns: col1, col2, ...

    This is intentionally compact — the full schema is only injected for
    the Analyst node after the planner has identified the relevant tables.

    Args:
        schema: Full schema dict as returned by ``extract_database_schema``.

    Returns:
        A newline-separated summary string (no sample rows, no types).
    """
    start_t = time.perf_counter()
    lines: list[str] = []
    for table_name, info in schema.items():
        desc = info.get("description", "No description available.")
        col_names = ", ".join(c["name"] for c in info.get("columns", []))
        lines.append(f"• {table_name}: {desc} | columns: {col_names}")
    summary = "\n".join(lines)
    logger.info(
        "Built schema summary for %d tables (%d chars, %d lines) in %.2fms",
        len(schema),
        len(summary),
        len(lines),
        (time.perf_counter() - start_t) * 1000,
    )
    return summary


# ─────────────────────────────────────────────────────────────────────────────
# Real Schema Extraction (public entry point)
# ─────────────────────────────────────────────────────────────────────────────
def extract_database_schema(
    uri: str,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> dict[str, Any]:
    """Introspect a live database and return a rich schema dictionary.

    For each table the output contains:
      • columns        — name, type, nullable, autoincrement
      • primary_keys   — list of PK column names
      • foreign_keys   — list of {column, referred_table, referred_column}
      • sample_rows    — up to 3 rows (binary values replaced with <Binary Data>)
      • description    — LLM-generated one-sentence description (async batch)

    LLM descriptions are fetched concurrently in batches of ``_BATCH_SIZE``
    to prevent the N+1 sequential rate-limit bottleneck.

    Args:
        uri: SQLAlchemy-compatible database URI
             (e.g. "sqlite:///school.db", "postgresql+psycopg2://user:pass@host/db").
        progress_callback: Optional callable for streaming live UI progress messages.

    Returns:
        A dictionary keyed by table name with the structure described above.
    """
    total_start_t = time.perf_counter()
    masked_uri = _mask_connection_uri(uri)
    logger.info("Starting schema extraction for URI: %s", masked_uri)

    if progress_callback:
        progress_callback("🔌 Connecting to database & initializing schema inspector...")

    connect_start_t = time.perf_counter()
    engine: Engine = create_engine(uri, echo=False)
    inspector = inspect(engine)
    dialect_name = engine.dialect.name
    driver_name = engine.driver
    connect_elapsed_ms = (time.perf_counter() - connect_start_t) * 1000

    logger.info(
        "Connected to database [dialect=%s, driver=%s] in %.1fms",
        dialect_name,
        driver_name,
        connect_elapsed_ms,
    )

    # ── Table discovery ──
    tables_start_t = time.perf_counter()
    table_names = inspector.get_table_names()
    tables_elapsed_ms = (time.perf_counter() - tables_start_t) * 1000
    table_count = len(table_names)

    logger.info(
        "Discovered %d table(s) in %.1fms: %s",
        table_count,
        tables_elapsed_ms,
        table_names if table_count <= 20 else f"{table_names[:20]} (+{table_count-20} more)",
    )

    if progress_callback:
        sample_preview = ", ".join(table_names[:6]) + ("..." if table_count > 6 else "")
        progress_callback(f"📋 Discovered {table_count} table(s): {sample_preview}")

    schema: dict[str, Any] = {}
    table_list: list[tuple[str, dict[str, Any]]] = []

    for idx, table_name in enumerate(table_names, 1):
        tbl_start_t = time.perf_counter()
        if progress_callback:
            progress_callback(
                f"🔍 Extracting columns & keys for '{table_name}' ({idx}/{table_count})..."
            )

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

        # ── Assemble table info ──
        table_info: dict[str, Any] = {
            "columns": columns,
            "primary_keys": primary_keys,
            "foreign_keys": foreign_keys,
            "sample_rows": sample_rows,
            "description": "",
        }

        schema[table_name] = table_info
        table_list.append((table_name, table_info))

        tbl_elapsed_ms = (time.perf_counter() - tbl_start_t) * 1000
        logger.debug(
            "Table '%s' introspected in %.1fms (cols=%d, PKs=%s, FKs=%d, sample_rows=%d)",
            table_name,
            tbl_elapsed_ms,
            len(columns),
            primary_keys,
            len(foreign_keys),
            len(sample_rows),
        )

    # ── Async batch-fetch all LLM descriptions in one pass ──
    if table_list:
        logger.info(
            "Fetching LLM descriptions for %d tables in batches of %d…",
            len(table_list),
            _BATCH_SIZE,
        )
        descriptions = _run_async_descriptions(table_list, progress_callback=progress_callback)
        for (table_name, _), desc in zip(table_list, descriptions):
            schema[table_name]["description"] = desc

    engine.dispose()
    total_elapsed = time.perf_counter() - total_start_t
    logger.info(
        "Schema extraction completed successfully: %d table(s) in %.2fs",
        len(schema),
        total_elapsed,
    )

    if progress_callback:
        progress_callback(
            f"✅ Schema extraction complete for {len(schema)} table(s) in {total_elapsed:.2f}s"
        )

    return schema
