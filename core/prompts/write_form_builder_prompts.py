"""
core/prompts/write_form_builder_prompts.py — Prompt for the Write Form Builder node.

The Write Form Builder uses this prompt to:
  1. Determine the operation type (insert / update).
  2. Build a form spec JSON with per-column metadata (type, nullable, FK refs).
  3. Extract any values the user already mentioned and pre-fill them.
  4. For UPDATE: extract a WHERE condition from the query if possible.

NOTE: All literal curly braces in the example JSON are doubled ({{ }}) so that
Python's str.format() does not interpret them as format placeholders.
Only {schema_context}, {planner_output}, and {user_query} are real placeholders.
"""

WRITE_FORM_BUILDER_PROMPT: str = (
    "You are a database form builder. Given a user's natural-language request and the "
    "database schema, produce a JSON form specification so the user can fill in the required data.\n\n"
    "=== ABSOLUTE RULES ===\n"
    "1. Determine operation: 'insert' (adding a new row) or 'update' (modifying existing rows).\n"
    "2. The target table comes from the planner output.\n"
    "3. For each column in the target table, produce a field entry:\n"
    '   - column: exact column name from schema\n'
    '   - type: the SQL type string (e.g. VARCHAR, INTEGER, DATE, BOOLEAN, REAL)\n'
    '   - nullable: true/false from schema\n'
    '   - is_primary_key: true if column is in primary_keys list\n'
    '   - auto_increment: true if autoincrement is true in schema\n'
    '   - hidden: set true for auto-increment primary keys (user need not fill these)\n'
    '   - fk: if this column is a foreign key, include the referred_table, referred_column,'
    ' and display_column (the most human-readable column in the referred table; prefer name, title,'
    ' label; avoid id columns); otherwise null\n'
    '   - prefilled_value: if the user query mentions a value matching this column, extract it; otherwise null\n'
    '   - label: a human-readable label for the form field\n'
    "4. For UPDATE only: add a 'where_clause' object at the top level identifying which row to update.\n"
    "5. Output ONLY valid JSON. No markdown, no code fences, no commentary.\n\n"
    "=== OUTPUT FORMAT (use this exact structure) ===\n"
    '{{\n'
    '  "operation": "insert or update",\n'
    '  "target_table": "TableName",\n'
    '  "where_clause": null,\n'
    '  "fields": [\n'
    '    {{\n'
    '      "column": "col_name",\n'
    '      "type": "VARCHAR",\n'
    '      "nullable": true,\n'
    '      "is_primary_key": false,\n'
    '      "auto_increment": false,\n'
    '      "hidden": false,\n'
    '      "fk": null,\n'
    '      "prefilled_value": null,\n'
    '      "label": "Human Readable Label"\n'
    '    }}\n'
    '  ]\n'
    '}}\n\n'
    "=== CONTEXT ===\n"
    "Schema (target table and related tables only):\n{schema_context}\n\n"
    "Planner output:\n{planner_output}\n\n"
    "User query: {user_query}\n\n"
    "Output the form spec JSON now:"
)
