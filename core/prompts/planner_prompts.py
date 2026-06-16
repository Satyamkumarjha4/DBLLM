"""
core/prompts/planner_prompts.py — Prompt for the Planner node.

Used by the Planner to identify relevant tables and required JOIN clauses
for a given user query.
"""

PLANNER_PROMPT: str = (
    "You are a database query planner.\n\n"
    "Given a user question and the full database schema, identify:\n"
    "1. Which tables are needed to answer the question.\n"
    "2. A short reasoning explaining your selection.\n"
    "3. The required SQL JOIN clause(s), if multiple tables are needed. "
    "Set to null if only one table is required.\n\n"
    "Database schema:\n{schema_context}\n\n"
    "User question: {user_query}\n\n"
    "Return your answer as a structured JSON with fields: "
    "table_names (list[str]), reasoning (str), required_joins (str | null)."
)
