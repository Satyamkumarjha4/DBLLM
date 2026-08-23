"""
scripts/verify_llm_personas.py — Per-Persona LLM Live Probe

Exercises every pipeline persona exactly the way the nodes use it, against
the live Groq account configured in ``.env``:

  1. guardrail  — IN_SCOPE and OUT_OF_SCOPE classification via the real prompt
  2. planner    — with_structured_output(PlannerOutput)
  3. analyst    — raw SELECT generation (fence-stripping included)
  4. speaker    — with_structured_output(SpeakerOutput), normal + error paths
  5. init       — one-sentence table description
  6. fallback   — injects a bogus primary model and proves the health-checked
                  fallback returns a working client

Usage:
    .venv/bin/python scripts/verify_llm_personas.py

Exit code 0 = all probes passed; 1 = at least one failure.
"""

from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path

# Make project packages importable regardless of the caller's cwd
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from langchain_core.messages import HumanMessage  # noqa: E402

from config import llm_config  # noqa: E402
from config.llm_config import get_llm_client  # noqa: E402
from core.prompts.analyst_prompts import ANALYST_PROMPT  # noqa: E402
from core.prompts.guardrail_prompts import GUARDRAIL_SCOPE_PROMPT  # noqa: E402
from core.prompts.speaker_prompts import SPEAKER_ERROR_PROMPT, SPEAKER_PROMPT  # noqa: E402
from models.schemas import PlannerOutput, SpeakerOutput  # noqa: E402

logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

SCHEMA_SUMMARY = (
    "• projects: Tracks internal projects with name, status and dates. "
    "| columns: id, name, status\n"
    "• tasks: Work items belonging to a project. "
    "| columns: id, project_id, title"
)

RESULTS: list[tuple[str, str, float, str]] = []  # (probe, status, ms, detail)


def _record(probe: str, ok: bool, ms: float, detail: str) -> None:
    RESULTS.append((probe, "PASS" if ok else "FAIL", ms, detail))


def probe_guardrail() -> None:
    llm, _ = get_llm_client(persona="guardrail")

    for question, expect_in_scope in [
        ("How many tasks does each project have?", True),
        ("What is the weather today?", False),
    ]:
        start = time.perf_counter()
        try:
            response = llm.invoke(
                [
                    HumanMessage(
                        content=GUARDRAIL_SCOPE_PROMPT.format(
                            schema_summary=SCHEMA_SUMMARY,
                            user_query=question,
                        )
                    )
                ]
            )
            classification = response.content.strip().upper()
            got_in_scope = "OUT_OF_SCOPE" not in classification
            ok = got_in_scope == expect_in_scope
            _record(
                f"guardrail [{'in-scope' if expect_in_scope else 'out-of-scope'}]",
                ok,
                (time.perf_counter() - start) * 1000,
                f"output={classification[:40]!r}",
            )
        except Exception as exc:
            _record(
                f"guardrail [{'in-scope' if expect_in_scope else 'out-of-scope'}]",
                False,
                (time.perf_counter() - start) * 1000,
                f"{type(exc).__name__}: {str(exc)[:80]}",
            )


def probe_planner() -> None:
    start = time.perf_counter()
    try:
        llm, _ = get_llm_client(persona="planner")
        result = llm.with_structured_output(PlannerOutput).invoke(
            [
                HumanMessage(
                    content=(
                        f"Database schema:\n{SCHEMA_SUMMARY}\n\n"
                        "User question: How many tasks are there for each project?\n"
                        "Return the structured plan."
                    )
                )
            ]
        )
        valid_tables = [t for t in result.table_names if t in ("projects", "tasks")]
        ok = bool(valid_tables) and len(result.table_names) <= 2
        _record(
            "planner (structured)",
            ok,
            (time.perf_counter() - start) * 1000,
            f"tables={result.table_names} joins={bool(result.required_joins)}",
        )
    except Exception as exc:
        _record(
            "planner (structured)",
            False,
            (time.perf_counter() - start) * 1000,
            f"{type(exc).__name__}: {str(exc)[:80]}",
        )


def probe_analyst() -> None:
    start = time.perf_counter()
    try:
        llm, _ = get_llm_client(persona="analyst")
        prompt = ANALYST_PROMPT.format(
            schema_context=(
                '{"projects": {"columns": [{"name": "id"}, {"name": "name"}]}, '
                '"tasks": {"columns": [{"name": "id"}, {"name": "project_id"}, {"name": "title"}]}}'
            ),
            table_names="projects, tasks",
            reasoning="join tasks to projects and group",
            required_joins="tasks.project_id = projects.id",
            user_query="How many tasks are there for each project?",
        )
        response = llm.invoke([HumanMessage(content=prompt)])
        sql = response.content.strip()
        if sql.startswith("```"):
            lines = [ln for ln in sql.split("\n") if not ln.strip().startswith("```")]
            sql = "\n".join(lines).strip()
        ok = sql.upper().startswith("SELECT") and "COUNT" in sql.upper()
        _record(
            "analyst (SQL gen)",
            ok,
            (time.perf_counter() - start) * 1000,
            sql.replace("\n", " ")[:90],
        )
    except Exception as exc:
        _record(
            "analyst (SQL gen)",
            False,
            (time.perf_counter() - start) * 1000,
            f"{type(exc).__name__}: {str(exc)[:80]}",
        )


def probe_speaker() -> None:
    llm, _ = get_llm_client(persona="speaker")

    probes = [
        (
            "speaker (normal)",
            SPEAKER_PROMPT.format(
                user_query="How many tasks per project?",
                db_results='[{"name": "ML Platform", "task_count": 2}]',
            ),
        ),
        (
            "speaker (error)",
            SPEAKER_ERROR_PROMPT.format(
                user_query="Show me everything",
                error="SQL execution failed: relation 'everthing' does not exist",
            ),
        ),
    ]
    for label, prompt in probes:
        start = time.perf_counter()
        try:
            result = llm.with_structured_output(SpeakerOutput).invoke(
                [HumanMessage(content=prompt)]
            )
            ok = isinstance(result.response, str) and len(result.response) > 10
            _record(
                label,
                ok,
                (time.perf_counter() - start) * 1000,
                result.response.replace("\n", " ")[:90],
            )
        except Exception as exc:
            _record(
                label,
                False,
                (time.perf_counter() - start) * 1000,
                f"{type(exc).__name__}: {str(exc)[:80]}",
            )


def probe_init() -> None:
    start = time.perf_counter()
    try:
        llm, _ = get_llm_client(persona="init")
        response = llm.invoke(
            [
                HumanMessage(
                    content=(
                        "Describe the table in one sentence.\n"
                        "Table name: tasks\nColumns: id, project_id, title"
                    )
                )
            ]
        )
        desc = response.content.strip()
        ok = len(desc) > 10 and "unavailable" not in desc.lower()
        _record(
            "init (description)",
            ok,
            (time.perf_counter() - start) * 1000,
            desc.replace("\n", " ")[:90],
        )
    except Exception as exc:
        _record(
            "init (description)",
            False,
            (time.perf_counter() - start) * 1000,
            f"{type(exc).__name__}: {str(exc)[:80]}",
        )


def probe_fallback() -> None:
    """Prove the health-check routes around a dead primary model."""
    start = time.perf_counter()
    original = llm_config._REGISTRY["init"]
    try:
        # Point the init persona at a model that cannot exist; the factory
        # must health-check it, fail, and hand back the working fallback.
        from config.llm_config import _ModelSpec  # noqa: PLC0415

        llm_config._REGISTRY["init"] = _ModelSpec(
            primary="nonexistent/bogus-model-for-fallback-test",
            fallback=original.fallback,
            temperature=original.temperature,
            max_tokens=original.max_tokens,
            reasoning_effort=original.reasoning_effort,
        )
        llm_config._HEALTH_CACHE.pop("nonexistent/bogus-model-for-fallback-test", None)

        client, _ = get_llm_client(persona="init")
        used_model = getattr(client, "model_name", "")
        ok = used_model == original.fallback
        _record(
            "fallback (bogus primary)",
            ok,
            (time.perf_counter() - start) * 1000,
            f"factory returned fallback model={used_model}",
        )
    except Exception as exc:
        _record(
            "fallback (bogus primary)",
            False,
            (time.perf_counter() - start) * 1000,
            f"{type(exc).__name__}: {str(exc)[:80]}",
        )
    finally:
        llm_config._REGISTRY["init"] = original


def main() -> int:
    if not os.getenv("GROQ_API_KEY"):
        print("ERROR: GROQ_API_KEY is not set (check .env).")
        return 1

    print("DBLLM persona live probes — this makes small real Groq calls.\n")
    probe_guardrail()
    probe_planner()
    probe_analyst()
    probe_speaker()
    probe_init()
    probe_fallback()

    width = max(len(p) for p, *_ in RESULTS)
    print(f"\n{'PROBE':{width}} | {'STATUS':6} | {'MS':>7} | DETAIL")
    print("-" * (width + 70))
    failed = 0
    for probe, status, ms, detail in RESULTS:
        if status == "FAIL":
            failed += 1
        print(f"{probe:{width}} | {status:6} | {ms:7.0f} | {detail}")

    total = len(RESULTS)
    print(f"\n{total - failed}/{total} probes passed.")
    if failed:
        print("RESULT: FAIL")
        return 1
    print("RESULT: ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
