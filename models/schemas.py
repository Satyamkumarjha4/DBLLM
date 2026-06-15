"""
models/schemas.py — Pydantic Models for LLM Structured Outputs

Defines the schema contracts that the LLM must adhere to when producing
structured responses for each pipeline node.
"""

from typing import Optional

from pydantic import BaseModel, Field


class PlannerOutput(BaseModel):
    """Schema for the Planner node's LLM output.

    The Planner inspects the user's natural-language query and the database
    schema context, then decides which tables are relevant and why.
    """

    table_names: list[str] = Field(
        ...,
        description="List of table names relevant to answering the user's query.",
    )
    reasoning: str = Field(
        ...,
        description="Short explanation of why these tables were selected.",
    )
    required_joins: Optional[str] = Field(
        default=None,
        description=(
            "SQL JOIN clause(s) needed to connect the selected tables, "
            "or None if only a single table is required."
        ),
    )


class SpeakerOutput(BaseModel):
    """Schema for the Speaker node's LLM output.

    The Speaker converts raw query results (or error messages) into a
    friendly, conversational response for the end-user.
    """

    response: str = Field(
        ...,
        description="A conversational, human-readable answer to the user's query.",
    )
