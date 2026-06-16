"""
core/prompts/init_prompts.py — Prompt for table description generation.

Used during session initialization to replace placeholder descriptions
with LLM-generated one-liners that capture the purpose of each table.
"""

INIT_TABLE_DESCRIPTION_PROMPT: str = (
    "You are a database documentation expert.\n"
    "Given the following table metadata, write exactly ONE concise sentence "
    "that describes the purpose and content of this table.\n\n"
    "Table name: {table_name}\n"
    "Columns: {columns}\n"
    "Primary keys: {primary_keys}\n"
    "Foreign keys: {foreign_keys}\n"
    "Sample rows: {sample_rows}\n\n"
    "Respond with ONLY the one-sentence description. No preamble, no markdown."
)
