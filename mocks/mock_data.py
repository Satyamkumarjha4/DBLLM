"""
mocks/mock_data.py — Phase 3 Expanded Mock Data Scenarios

Provides static data representing a "Students & Courses" database with four
distinct query scenarios for end-to-end testing of the LangGraph pipeline
without any live DB or LLM calls.

Scenarios:
  • SCENARIO_NORMAL       — Simple aggregation (count above threshold)
  • SCENARIO_TABLE        — Tabular multi-column result set
  • SCENARIO_CHART        — Pie/bar chart-ready grade distributions
  • SCENARIO_OUT_OF_SCOPE — Out-of-domain rejection (no SQL generated)
"""

from typing import Any


# ─────────────────────────────────────────────────────────────────────
# Mock Schema Context
# Mirrors the output structure of tools.init_tools.extract_database_schema
# ─────────────────────────────────────────────────────────────────────
MOCK_SCHEMA_CONTEXT: dict[str, Any] = {
    "students": {
        "columns": [
            {"name": "id", "type": "INTEGER", "nullable": False, "autoincrement": True},
            {"name": "name", "type": "VARCHAR(100)", "nullable": False, "autoincrement": False},
            {"name": "email", "type": "VARCHAR(150)", "nullable": True, "autoincrement": False},
            {"name": "enrollment_date", "type": "DATE", "nullable": True, "autoincrement": False},
        ],
        "primary_keys": ["id"],
        "foreign_keys": [],
        "sample_rows": [
            {"id": 1, "name": "Alice Johnson", "email": "alice@university.edu", "enrollment_date": "2024-01-15"},
            {"id": 2, "name": "Bob Smith", "email": "bob@university.edu", "enrollment_date": "2024-01-20"},
            {"id": 3, "name": "Charlie Lee", "email": "charlie@university.edu", "enrollment_date": "2024-02-01"},
        ],
        "description": "Stores enrolled student records with contact and enrollment info.",
    },
    "courses": {
        "columns": [
            {"name": "id", "type": "INTEGER", "nullable": False, "autoincrement": True},
            {"name": "course_name", "type": "VARCHAR(200)", "nullable": False, "autoincrement": False},
            {"name": "instructor", "type": "VARCHAR(100)", "nullable": True, "autoincrement": False},
            {"name": "credits", "type": "INTEGER", "nullable": False, "autoincrement": False},
        ],
        "primary_keys": ["id"],
        "foreign_keys": [],
        "sample_rows": [
            {"id": 101, "course_name": "Math", "instructor": "Dr. Euler", "credits": 3},
            {"id": 102, "course_name": "Science", "instructor": "Dr. Curie", "credits": 4},
            {"id": 103, "course_name": "English", "instructor": "Prof. Shakespeare", "credits": 3},
        ],
        "description": "Course catalog with instructor assignments and credit hours.",
    },
    "grades": {
        "columns": [
            {"name": "id", "type": "INTEGER", "nullable": False, "autoincrement": True},
            {"name": "student_id", "type": "INTEGER", "nullable": False, "autoincrement": False},
            {"name": "course_id", "type": "INTEGER", "nullable": False, "autoincrement": False},
            {"name": "score", "type": "FLOAT", "nullable": False, "autoincrement": False},
            {"name": "grade_letter", "type": "CHAR(2)", "nullable": True, "autoincrement": False},
        ],
        "primary_keys": ["id"],
        "foreign_keys": [
            {"column": "student_id", "referred_table": "students", "referred_column": "id"},
            {"column": "course_id", "referred_table": "courses", "referred_column": "id"},
        ],
        "sample_rows": [
            {"id": 1, "student_id": 1, "course_id": 101, "score": 92.5, "grade_letter": "A"},
            {"id": 2, "student_id": 2, "course_id": 102, "score": 78.0, "grade_letter": "B+"},
            {"id": 3, "student_id": 3, "course_id": 103, "score": 85.3, "grade_letter": "A-"},
        ],
        "description": "Student grades per course, linking students and courses tables.",
    },
}


# ─────────────────────────────────────────────────────────────────────
# Scenario 1 — NORMAL
# Question: "How many students scored above 60?"
# ─────────────────────────────────────────────────────────────────────
SCENARIO_NORMAL: dict[str, Any] = {
    "scenario_type": "normal",
    "question": "How many students scored above 60?",
    "is_in_scope": True,
    "planner_output": {
        "table_names": ["students", "grades"],
        "reasoning": (
            "The user wants a count of students whose score exceeds 60. "
            "We need the 'students' table for student identity and the "
            "'grades' table for score data. A JOIN on students.id = "
            "grades.student_id is required."
        ),
        "required_joins": "students.id = grades.student_id",
    },
    "generated_sql": (
        "SELECT COUNT(DISTINCT s.id) AS student_count "
        "FROM students s "
        "JOIN grades g ON s.id = g.student_id "
        "WHERE g.score > 60;"
    ),
    "db_results": [{"student_count": 42}],
    "final_response": (
        "📊 **42 students** scored above 60 across all courses. "
        "Would you like a breakdown by course?"
    ),
}


# ─────────────────────────────────────────────────────────────────────
# Scenario 2 — TABLE
# Question: "List top 10 students in Math, Science, and English."
# ─────────────────────────────────────────────────────────────────────
SCENARIO_TABLE: dict[str, Any] = {
    "scenario_type": "table",
    "question": "List top 10 students in Math, Science, and English.",
    "is_in_scope": True,
    "planner_output": {
        "table_names": ["students", "courses", "grades"],
        "reasoning": (
            "The user wants the top 10 students across Math, Science, and English. "
            "We need all three tables: 'students' for names, 'courses' to filter "
            "by course name, and 'grades' for scores. Requires a three-way JOIN."
        ),
        "required_joins": (
            "students.id = grades.student_id AND courses.id = grades.course_id"
        ),
    },
    "generated_sql": (
        "SELECT s.name, c.course_name, g.score "
        "FROM students s "
        "JOIN grades g ON s.id = g.student_id "
        "JOIN courses c ON c.id = g.course_id "
        "WHERE c.course_name IN ('Math', 'Science', 'English') "
        "ORDER BY g.score DESC "
        "LIMIT 10;"
    ),
    "db_results": [
        {"name": "Alice Johnson", "course_name": "Math", "score": 98.5},
        {"name": "Diana Prince", "course_name": "Science", "score": 97.2},
        {"name": "Eve Adams", "course_name": "English", "score": 96.8},
        {"name": "Bob Smith", "course_name": "Math", "score": 95.1},
        {"name": "Frank Castle", "course_name": "Science", "score": 94.7},
        {"name": "Grace Hopper", "course_name": "English", "score": 93.3},
        {"name": "Charlie Lee", "course_name": "Math", "score": 92.0},
        {"name": "Hank Pym", "course_name": "Science", "score": 91.5},
        {"name": "Ivy Chen", "course_name": "English", "score": 90.8},
        {"name": "Jack Ryan", "course_name": "Math", "score": 89.9},
    ],
    "final_response": (
        "📋 Here are the **top 10 students** across Math, Science, and English:"
    ),
}


# ─────────────────────────────────────────────────────────────────────
# Scenario 3 — CHART
# Question: "Show me a pie chart of grade distributions."
# ─────────────────────────────────────────────────────────────────────
SCENARIO_CHART: dict[str, Any] = {
    "scenario_type": "chart",
    "question": "Show me a pie chart of grade distributions.",
    "is_in_scope": True,
    "planner_output": {
        "table_names": ["grades"],
        "reasoning": (
            "The user wants a visual breakdown of grade distributions. "
            "We need the 'grades' table to count occurrences of each "
            "grade letter. No joins required."
        ),
        "required_joins": None,
    },
    "generated_sql": (
        "SELECT grade_letter AS grade, COUNT(*) AS count "
        "FROM grades "
        "GROUP BY grade_letter "
        "ORDER BY count DESC;"
    ),
    "db_results": [
        {"grade": "A", "count": 15},
        {"grade": "A-", "count": 12},
        {"grade": "B+", "count": 18},
        {"grade": "B", "count": 22},
        {"grade": "B-", "count": 10},
        {"grade": "C+", "count": 8},
        {"grade": "C", "count": 5},
        {"grade": "D", "count": 3},
        {"grade": "F", "count": 2},
    ],
    "final_response": (
        "📊 Here's the **grade distribution** across all courses:"
    ),
}


# ─────────────────────────────────────────────────────────────────────
# Scenario 4 — OUT OF SCOPE
# Question: "What is the weather?"
# ─────────────────────────────────────────────────────────────────────
SCENARIO_OUT_OF_SCOPE: dict[str, Any] = {
    "scenario_type": "out_of_scope",
    "question": "What is the weather?",
    "is_in_scope": False,
    "planner_output": None,
    "generated_sql": None,
    "db_results": None,
    "final_response": (
        "🚫 I'm sorry, but that question is outside the scope of your database. "
        "I can only help with queries related to **students**, **courses**, and "
        "**grades**. Please try a database-related question!"
    ),
}


# ─────────────────────────────────────────────────────────────────────
# Helper: Route query to the correct mock scenario
# ─────────────────────────────────────────────────────────────────────
def get_mock_data(query: str) -> dict[str, Any]:
    """Inspect the query for keywords and return the matching mock scenario.

    Routing logic:
      • "top 10"  → SCENARIO_TABLE
      • "chart"   → SCENARIO_CHART
      • "weather" → SCENARIO_OUT_OF_SCOPE
      • default   → SCENARIO_NORMAL

    Args:
        query: The user's natural-language question.

    Returns:
        A scenario dictionary with keys: scenario_type, question,
        is_in_scope, planner_output, generated_sql, db_results,
        final_response.
    """
    q = query.lower()

    if "top 10" in q:
        return SCENARIO_TABLE
    if "chart" in q:
        return SCENARIO_CHART
    if "weather" in q:
        return SCENARIO_OUT_OF_SCOPE

    return SCENARIO_NORMAL
