"""
core/prompts/intent_prompts.py — Prompt for the Intent Classifier node.

Classifies user queries as READ (SELECT), WRITE (INSERT/UPDATE), or BLOCKED
(any destructive operation like DELETE, DROP, ALTER, TRUNCATE).
"""

INTENT_CLASSIFIER_PROMPT: str = (
    "You are an intent classifier for a database assistant.\n\n"
    "Classify the user's query as exactly one of:\n"
    "  READ  — User wants to view, query, search, list, count, or summarize data.\n"
    "  WRITE — User wants to add a new record, insert new data, update or modify existing data.\n"
    "  BLOCKED — User wants to delete, remove, destroy, drop, truncate, or alter the database structure.\n\n"
    "=== RULES ===\n"
    "1. If the user says DELETE, REMOVE, ERASE, DROP, TRUNCATE, DESTROY, or WIPE → respond BLOCKED.\n"
    "2. If the user says ADD, INSERT, CREATE A RECORD, PUT, ENTER → respond WRITE.\n"
    "3. If the user says UPDATE, MODIFY, CHANGE, EDIT, SET, CORRECT → respond WRITE.\n"
    "4. If intent is unclear, default to READ (fail-safe).\n"
    "5. Respond with ONLY one word: READ, WRITE, or BLOCKED. No explanation.\n\n"
    "=== DATABASE CONTEXT ===\n"
    "{schema_summary}\n\n"
    "User query: {user_query}\n\n"
    "Intent:"
)
