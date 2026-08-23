# DBLLM — Model Registry

> This document tracks all LLM models used in the DBLLM pipeline, their roles, and configuration.
> **Status:** Updated 2026-08-23 after the QA-driven registry fix — all five active personas verified working via `scripts/verify_llm_personas.py` (8/8 probes passed).
> Every model below is confirmed present in the configured Groq account's catalog.

---

## Models in Use

| Model Name                          | Fallback                        | Provider | Node / Purpose               | Temperature | Max Tokens | Reasoning Effort | Notes                                                              |
|-------------------------------------|---------------------------------|----------|------------------------------|-------------|------------|------------------|--------------------------------------------------------------------|
| openai/gpt-oss-20b                  | openai/gpt-oss-safeguard-20b    | Groq     | Guardrail                    | 0.0         | 300        | low              | Instruction-following classifier; exact IN_SCOPE/OUT_OF_SCOPE label |
| qwen/qwen3.6-27b                    | groq/compound-mini              | Groq     | Planner                      | 0.4         | 2048       | —                | Structured output (PlannerOutput); correct table subsetting        |
| openai/gpt-oss-120b                 | qwen/qwen3.6-27b                | Groq     | Analyst                      | 0.1         | 4096       | —                | Strongest SQL generation; verified correct JOIN/GROUP BY output   |
| openai/gpt-oss-20b                  | qwen/qwen3.6-27b                | Groq     | Speaker                      | 0.7         | 1024       | low              | Conversational prose via SpeakerOutput structured output           |
| openai/gpt-oss-20b                  | groq/compound-mini              | Groq     | Init (Table Descriptions)    | 0.2         | 1024       | low              | Fast one-sentence descriptions, batched 5-at-a-time               |
| groq/compound                       | llama-3.3-70b-versatile *        | Groq     | Summarization Middleware *(future)* | 0.3  | 1024       | —                | Not yet implemented (`middleware/` reserved)                       |
| groq/compound                       | llama-3.3-70b-versatile *        | Groq     | Query Validation Middleware *(future)* | 0.0 | 256        | —                | Not yet implemented                                                |
| openai/gpt-oss-20b                  | groq/compound-mini              | Groq     | Human-in-the-Loop *(future)* | 0.5         | 512        | —                | Not yet implemented                                                |

\* `llama-3.3-70b-versatile` is **not available** on the current Groq account — see "Retired Models" below. These future-phase fallbacks must be re-pointed (e.g. to `qwen/qwen3.6-27b`) when the middleware is implemented.

---

## Retired Models (removed 2026-08-23)

| Model | Was used for | Why removed |
|-------|--------------|-------------|
| `canopylabs/orpheus-v1-english` | Speaker | It is a **TTS (text-to-speech) synthesis model** — cannot produce text/JSON structured output. Live probe: 400 `model_terms_required`; even with terms accepted, `with_structured_output(SpeakerOutput)` is impossible on a TTS model. Re-introduce only if a voice-output path is added, behind an interface-type switch. |
| `meta-llama/llama-prompt-guard-2-22m` | Guardrail | Fine-tuned prompt-injection **classifier that ignores instruction prompts** — live probe returned a raw probability string (`'0.0037…'`) instead of `IN_SCOPE`/`OUT_OF_SCOPE`, so the out-of-scope rejection never fired. `openai/gpt-oss-safeguard-20b` remains available as the guardrail fallback. |
| `qwen/qwen3-32b` | Planner | Removed from the Groq catalog (404 `model_not_found` on every call). Replaced by `qwen/qwen3.6-27b`. |
| `llama-3.3-70b-versatile` | Init / fallbacks | No longer present in the account's catalog (404 `model_not_found`). Replaced by `openai/gpt-oss-20b` / `qwen/qwen3.6-27b`. |

---

## Health-Checked Fallback

`config/llm_config.get_llm_client()` guards every persona with a **one-time health check per model per process**:

1. Each model id is pinged once with a minimal 1-token request; the outcome is cached in `_HEALTH_CACHE`.
2. If the primary model is unhealthy (unknown id → 404, unaccepted terms → 400, auth/quota errors), the factory logs a `fallback_engaged` warning and returns a client for the fallback model.
3. If both primary and fallback fail, `RuntimeError` is raised — no silent degradation.

This closes the defect where `ChatGroq(...)` construction never validated model ids, so failures surfaced only at `invoke()` time in the nodes (bypassing the fallback entirely).

**Reasoning effort:** gpt-oss models are reasoning models whose reasoning trace consumes the token budget before any visible output. Small/fast personas (guardrail, speaker, init) therefore set `reasoning_effort="low"` and the guardrail carries a raised `max_tokens=300`.

**Verification:** run `.venv/bin/python scripts/verify_llm_personas.py` — probes all five personas (including both guardrail classifications and both speaker paths) plus a fallback simulation, and exits non-zero on any failure.

---

## Model Selection Criteria

| Criterion                  | Guardrail          | Planner              | Analyst              | Speaker              | Init                 |
|----------------------------|--------------------|----------------------|----------------------|----------------------|----------------------|
| Latency requirement        | < 1s (fast)        | < 2s (moderate)      | < 10s (acceptable)   | < 2s (moderate)      | Batched (5 parallel) |
| Structured output          | None (one label)   | Tool/JSON mode       | None (raw SQL text)  | Tool/JSON mode       | None (one sentence)  |
| Token cost priority        | Very low (20B)     | Medium (27B)         | High, justified (120B) | Low (20B)          | Low (20B)            |
| Reasoning depth            | Minimal (`low`)    | Moderate             | Deep                 | Minimal (`low`)      | Minimal (`low`)      |

Measured single-call latencies from the 2026-08-23 probe run: guardrail ≈ 0.4s, planner ≈ 1.7s, analyst ≈ 1.0s, speaker ≈ 0.3–0.5s, init ≈ 0.5s.

---

## Per-Node Model Assignment

### Guardrail Node
- **Model:** `openai/gpt-oss-20b` · **Fallback:** `openai/gpt-oss-safeguard-20b`
- **Why:** General instruction-following model that reliably emits the exact `IN_SCOPE`/`OUT_OF_SCOPE` label required by `GUARDRAIL_SCOPE_PROMPT` (verified both directions). The safeguard variant stays in the loop as fallback.
- **Config:** Temperature `0.0`, max tokens `300`, reasoning effort `low`. Runs first on every query — cheap and fast keeps total pipeline latency in check.

### Planner Node
- **Model:** `qwen/qwen3.6-27b` · **Fallback:** `groq/compound-mini`
- **Why:** Strong structured-output support for `PlannerOutput`; correctly selects table subsets (e.g. only `projects` for a single-table question) and emits JOIN clauses.
- **Config:** Temperature `0.4`, max tokens `2048`.

### Analyst Node
- **Model:** `openai/gpt-oss-120b` · **Fallback:** `qwen/qwen3.6-27b`
- **Why:** The deepest reasoner in the registry at the only node where quality outweighs latency. Verified generating correct multi-table `LEFT JOIN + GROUP BY` SQL from natural language.
- **Config:** Temperature `0.1`, max tokens `4096`.

### Speaker Node
- **Model:** `openai/gpt-oss-20b` · **Fallback:** `qwen/qwen3.6-27b`
- **Why:** Produces fluent conversational markdown (bullets, bold labels) from `db_results` via `SpeakerOutput`, on both the normal and error paths.
- **Config:** Temperature `0.7`, max tokens `1024`, reasoning effort `low`.

### Init (Table Description Generator)
- **Model:** `openai/gpt-oss-20b` · **Fallback:** `groq/compound-mini`
- **Why:** Accurate one-sentence table descriptions at low cost; descriptions are fetched concurrently in batches of 5, so per-call speed matters more than depth.
- **Config:** Temperature `0.2`, max tokens `1024`, reasoning effort `low`. Runs once per connection; output cached in `db_schema_context` / `schema_summary`.

### Summarization Middleware *(future)*
- **Model:** `groq/compound` — re-validate availability when implemented.

### Query Validation Middleware *(future)*
- **Model:** `groq/compound` — re-validate availability when implemented.

### Human-in-the-Loop Node *(future)*
- **Model:** `openai/gpt-oss-20b` — available; confirmation/clarification prompts.

---

## Langfuse Tracing

Integrated (Phase 4): one trace per query via a single `CallbackHandler` passed at `graph_app.invoke()` level, with `langfuse_session_id` grouping and `["dbllm", "text-to-sql"]` tags. Disabled gracefully when credentials are missing. Per-node spans capture model name, token usage, input/output, and latency automatically.

Known minor issue (QA doc D12): the handler is currently attached both at client construction and at invoke level — verify for duplicate spans and consolidate to one attachment point.
