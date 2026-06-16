# DBLLM — Model Registry
 
> This document tracks all LLM models used in the DBLLM pipeline, their roles, and configuration.
> **Status:** Updated after Phase 4 (LLM Integration) — model assignments complete, Langfuse tracing pending.
 
---
 
## Models in Use
 
| Model Name                          | Fallback                        | Provider | Node / Purpose               | Temperature | Max Tokens | Notes                                                                 |
|-------------------------------------|---------------------------------|----------|------------------------------|-------------|------------|-----------------------------------------------------------------------|
| qwen/qwen3-32b                      | groq/compound-mini              | Groq     | Planner                      | 0.4         | 2048       | Hybrid thinking mode enabled; toggle thinking budget per call         |
| openai/gpt-oss-120b                 | qwen/qwen3-32b                  | Groq     | Analyst                      | 0.1         | 4096       | Parallel tool calling enabled; latency acceptable at this node        |
| canopylabs/orpheus-v1-english       | llama-3.3-70b-versatile         | Groq     | Speaker                      | 0.7         | 1024       | TTS/voice synthesis layer; fallback handles text-only response path   |
| meta-llama/llama-prompt-guard-2-22m | openai/gpt-oss-safeguard-20b    | Groq     | Guardrail                    | 0.0         | 50         | Binary classifier; near-zero output; blocks before any LLM call      |
| llama-3.3-70b-versatile             | qwen/qwen3-32b                  | Groq     | Init (Table Descriptions)    | 0.2         | 1024       | Use llama-3.3-70b-versatile for schema/table description tasks. |
| groq/compound                       | llama-3.3-70b-versatile         | Groq     | Summarization Middleware      | 0.3         | 1024       | Multi-tool parallel fetch then summarize; agentic compound workflow   |
| groq/compound                       | llama-3.3-70b-versatile         | Groq     | Query Validation Middleware   | 0.0         | 256        | Deterministic validation; structured JSON output mode preferred       |
| openai/gpt-oss-20b                  | groq/compound-mini              | Groq     | Human-in-the-Loop             | 0.5         | 512        | Lightweight confirmation/clarification model; mid-tier quality        |
 
---
 
## Model Selection Criteria
 
| Criterion                  | Guardrail          | Planner              | Analyst              | Speaker              | Init                 | Summarizer           | Query Validation     | HITL                 |
|----------------------------|--------------------|----------------------|----------------------|----------------------|----------------------|----------------------|----------------------|----------------------|
| Latency requirement        | < 200ms (critical) | < 1s (important)     | < 10s (acceptable)   | < 2s (important)     | < 3s (moderate)      | < 2s (important)     | < 500ms (important)  | < 3s (moderate)      |
| Structured output / tools  | None (classifier)  | Tool calling         | Parallel tool calling| None (generation)    | JSON schema          | Parallel tool calling| JSON mode            | Optional             |
| Token cost priority        | Very low           | Medium               | High (justified)     | Medium               | Medium               | Medium               | Low                  | Low                  |
| Context window need        | Small (< 2K)       | Medium (8K)          | Large (32K+)         | Small (2K)           | Medium (8K)          | Medium (8K)          | Small (4K)           | Small (4K)           |
| Reasoning depth            | None               | Moderate (thinking)  | Deep                 | None                 | Low                  | Low–medium           | Low                  | Low                  |
 
---
 
## Per-Node Model Assignment
 
### Guardrail Node
- **Model:** `meta-llama/llama-prompt-guard-2-22m`
- **Fallback:** `openai/gpt-oss-safeguard-20b`
- **Why:** Purpose-built prompt injection and safety classifier. At 22M parameters it is the fastest model in the pipeline and produces a binary pass/block signal with negligible token output. Sits before every other node — any latency here multiplies across the system.
- **Config:**
  - Temperature: `0.0` — deterministic classification only
  - Max Tokens: `50` — output is a label, not prose
  - Mode: classifier (no tool calling, no system prompt needed beyond label schema)
  - Trigger: every incoming user message, before routing to Planner
---
 
### Planner Node
- **Model:** `qwen/qwen3-32b`
- **Fallback:** `groq/compound-mini`
- **Why:** Qwen3-32B natively supports a hybrid thinking mode — it can reason step-by-step when the query is complex or skip straight to a plan when it is simple. This is critical for a Planner that must both call tools and produce a structured task plan.
- **Config:**
  - Temperature: `0.4` — allow some flexibility in plan structure
  - Max Tokens: `2048` — room for a multi-step plan with tool calls
  - Tool calling: enabled (structured JSON plan output)
  - Thinking mode: adaptive (enable for ambiguous or multi-step queries)
---
 
### Analyst Node
- **Model:** `openai/gpt-oss-120b`
- **Fallback:** `qwen/qwen3-32b` (with extended thinking enabled)
- **Why:** Largest model in the registry at 120B parameters. The Analyst is the only node where latency can be sacrificed — depth of reasoning matters more. Parallel tool calling lets it fan out multiple data lookups simultaneously while reasoning over context.
- **Config:**
  - Temperature: `0.1` — near-deterministic for analytical accuracy
  - Max Tokens: `4096` — sufficient for multi-step reasoning + structured output
  - Tool calling: parallel mode enabled
  - Context window: request full available window (32K+ preferred)
---
 
### Speaker Node
- **Model:** `canopylabs/orpheus-v1-english`
- **Fallback:** `llama-3.3-70b-versatile`
- **Why:** Orpheus is a high-fidelity English TTS (text-to-speech) synthesis model from Canopy Labs — ideal when the pipeline produces voice output for end users. If the Speaker node outputs text only (e.g. a chat interface), route directly to the fallback `llama-3.3-70b-versatile`, which produces fluent, user-facing prose.
- **Config:**
  - Temperature: `0.7` — natural, expressive generation quality
  - Max Tokens: `1024` — conversational response length
  - Mode: switch on interface type — TTS path (Orpheus) vs text path (llama-3.3-70b)
---
 
### Init (Table Description Generator)
- **Model:** `llama-3.3-70b-versatile`
- **Fallback:** `qwen/qwen3-32b`
- **Why:** `llama-3.3-70b-versatile`, produces accurate, well-structured natural language descriptions of database tables and columns — suitable for seeding the Analyst's context.
- **Config:**
  - Temperature: `0.2` — factual, low-variance descriptions
  - Max Tokens: `1024` — enough for full schema description per table
  - Output format: JSON schema or structured markdown per table
  - Runs once at session init; output cached for subsequent nodes
---
 
### Summarization Middleware
- **Model:** `groq/compound`
- **Fallback:** `llama-3.3-70b-versatile`
- **Why:** Groq's compound model is purpose-built for agentic multi-tool workflows — it can call tools in parallel to gather data, then consolidate into a clean summary. This matches exactly what a summarization middleware step needs.
- **Config:**
  - Temperature: `0.3`
  - Max Tokens: `1024`
  - Tool calling: parallel mode enabled
  - Output: structured summary JSON or markdown block
---
 
### Query Validation Middleware
- **Model:** `groq/compound`
- **Fallback:** `llama-3.3-70b-versatile`
- **Why:** Reuses compound for its reliable structured output and fast inference. Validation requires deterministic behaviour — the model must return a strict pass/fail JSON with a reason field, not creative prose.
- **Config:**
  - Temperature: `0.0` — fully deterministic
  - Max Tokens: `256` — validation output is compact
  - Output mode: JSON mode enforced (structured `{ valid: bool, reason: string }`)
  - No tool calling required at this step
---
 
### Human-in-the-Loop Node
- **Model:** `openai/gpt-oss-20b`
- **Fallback:** `groq/compound-mini`
- **Why:** HITL requests are short clarification or confirmation prompts sent to a human operator. A mid-weight 20B model produces readable, well-formed questions without the cost of the 120B Analyst. Compound-mini fallback keeps latency low if the primary is unavailable.
- **Config:**
  - Temperature: `0.5` — clear and slightly adaptive phrasing
  - Max Tokens: `512` — brief confirmation or question only
  - No tool calling required
  - Prompt pattern: always include context summary + a single specific question
---
 
## Langfuse Tracing
 
*Tracing configuration and token monitoring details will be added here after Langfuse integration in Phase 4.*
 
**Planned trace fields per node:**
 
| Field              | Description                                      |
|--------------------|--------------------------------------------------|
| `node_name`        | Pipeline node identifier (e.g. `planner`)        |
| `model_used`       | Actual model called (primary or fallback)        |
| `prompt_tokens`    | Input token count                                |
| `completion_tokens`| Output token count                               |
| `latency_ms`       | End-to-end node latency in milliseconds          |
| `fallback_triggered` | Boolean — whether primary model was bypassed   |
| `tool_calls`       | Number of parallel tool calls made (if any)      |
| `session_id`       | Shared ID across all nodes in one pipeline run   |
 
 