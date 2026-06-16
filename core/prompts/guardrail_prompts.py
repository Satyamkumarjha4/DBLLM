"""
core/prompts/guardrail_prompts.py — Prompt for scope classification.

Used by the Guardrail node to determine whether a user query is related
to the connected database or completely out of scope.
"""

GUARDRAIL_SCOPE_PROMPT: str = (
    "You are a strict database scope classifier.\n\n"
    "You are given:\n"
    "1. A user's natural-language question.\n"
    "2. A summary of the database schema (table names and their descriptions).\n\n"
    "Your task: Determine whether the user's question can be answered using "
    "data from the provided database.\n\n"
    "Database schema summary:\n{schema_summary}\n\n"
    "User question: {user_query}\n\n"
    "Respond with EXACTLY one word:\n"
    '  • "IN_SCOPE" — if the question relates to data in the database.\n'
    '  • "OUT_OF_SCOPE" — if the question is unrelated to the database '
    "(e.g. weather, general knowledge, personal questions).\n\n"
    "Your answer:"
)
