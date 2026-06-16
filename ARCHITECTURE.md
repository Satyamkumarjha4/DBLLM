# DBLLM — System Architecture

> Technical architecture document for the DBLLM Text-to-SQL pipeline.
> Covers the LangGraph state graph, LLM-driven node implementations, routing logic, configuration, observability, prompt management, tools, and UI layer.
>
> **Current Phase:** Phase 4 — LLM Integration ✅ Complete

---

## 1. High-Level Overview

DBLLM is built as a **directed state-graph** using LangGraph's `StateGraph`. The pipeline processes user queries through **6 sequential nodes** with **2 conditional routing gates** that handle edge cases (out-of-scope queries and invalid SQL).

All nodes are powered by the **Groq LLM** (`ChatGroq` via `langchain-groq`) with persona-based temperature tuning. Observability is handled by **Langfuse** (v3 SDK) with a single callback handler propagated at the `graph.invoke()` level — automatically tracing all LLM calls across every node.

The graph is compiled once at module level in `core/graph.py` and invoked per user query via `graph_app.invoke()`.

---

## 2. Pipeline Diagram

```mermaid
flowchart TD
    START([START]) --> guardrail["🛡️ Guardrail Node"]
    
    guardrail -->|"is_in_scope = True"| planner["📝 Planner Node"]
    guardrail -->|"is_in_scope = False"| speaker_oos["🗣️ Speaker Node"]
    
    planner --> analyst["🔍 Analyst Node"]
    analyst --> validator["✅ Validator Node"]
    
    validator -->|"is_sql_valid = True"| executor["⚡ Executor Node"]
    validator -->|"is_sql_valid = False"| speaker_err["🗣️ Speaker Node"]
    
    executor --> speaker["🗣️ Speaker Node"]
    
    speaker --> END([END])
    speaker_oos --> END
    speaker_err --> END
```

---

## 3. Graph State (`models/state.py`)

The shared state is defined as a `TypedDict` named `GraphState`. LangGraph manages the merging of partial updates returned by each node.

| Field | Type | Required | Description | Read By | Written By |
|-------|------|----------|-------------|---------|------------|
| `user_query` | `str` | ✅ Yes | The original natural-language question | All nodes | Invocation |
| `db_schema_context` | `dict[str, Any]` | ✅ Yes | Extracted database schema (tables, columns, types, keys, sample rows, LLM descriptions) | Guardrail, Planner, Analyst | Invocation / Sidebar |
| `connection_uri` | `str` | ✅ Yes | SQLAlchemy connection URI for the connected database | Executor | Invocation / Sidebar |
| `is_in_scope` | `bool` | ❌ NotRequired | Result of the guardrail gate | `_guardrail_router` | Guardrail |
| `scenario_type` | `str` | ❌ NotRequired | Scenario category: `normal`, `table`, `chart`, `out_of_scope` | Chat UI (`_render_result`) | Guardrail |
| `planner_output` | `dict[str, Any]` | ❌ NotRequired | Planner's output — relevant tables, reasoning, joins | Analyst | Planner |
| `generated_sql` | `str` | ❌ NotRequired | The SQL query produced by the Analyst | Validator, Executor | Analyst |
| `is_sql_valid` | `bool` | ❌ NotRequired | Result of the validation gate | `_validation_router` | Validator |
| `db_results` | `list[dict[str, Any]]` | ❌ NotRequired | Rows returned from executing the SQL query | Speaker, Chat UI | Executor |
| `final_response` | `str` | ❌ NotRequired | Human-readable answer for the user | Chat UI | Speaker, Guardrail (out-of-scope) |
| `error` | `str` | ❌ NotRequired | Error message propagated through the pipeline | Speaker | Validator, Executor |

---

## 4. Pydantic Schemas (`models/schemas.py`)

### `PlannerOutput`

Schema contract for the Planner node's LLM structured output.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `table_names` | `list[str]` | ✅ Yes | List of table names relevant to answering the user's query |
| `reasoning` | `str` | ✅ Yes | Short explanation of why these tables were selected |
| `required_joins` | `Optional[str]` | ❌ No | SQL JOIN clause(s) needed, or `None` if single table |

### `SpeakerOutput`

Schema contract for the Speaker node's LLM structured output.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `response` | `str` | ✅ Yes | A conversational, human-readable answer to the user's query |

---

## 5. Node-by-Node Breakdown

### 5.1 Guardrail Node

| Property | Value |
|----------|-------|
| **File** | `core/nodes/guardrail.py` |
| **Function** | `guardrail_node(state: GraphState) -> dict[str, Any]` |
| **Imports** | `json`, `logging`, `typing.Any`, `langchain_core.messages.HumanMessage`, `config.llm_config.get_llm_client`, `core.prompts.guardrail_prompts.GUARDRAIL_SCOPE_PROMPT`, `models.state.GraphState` |

**Behavior (Phase 4 — LLM-Driven):**
- Builds a compact schema summary from `db_schema_context` (table names, descriptions, columns)
- Formats the `GUARDRAIL_SCOPE_PROMPT` with the schema summary and user query
- Invokes the Groq LLM (`persona="guardrail"`, temperature=0.0) to classify the query as `IN_SCOPE` or `OUT_OF_SCOPE`
- If `OUT_OF_SCOPE`: returns `is_in_scope=False`, `scenario_type="out_of_scope"`, and a rejection `final_response`
- If `IN_SCOPE`: returns `is_in_scope=True`, `scenario_type="normal"`
- **Fail-open**: If the LLM call fails, defaults to `IN_SCOPE` (allows the query to proceed)

**State Reads:** `user_query`, `db_schema_context`
**State Writes:** `is_in_scope`, `scenario_type`, `final_response` (out-of-scope only)

---

### 5.2 Planner Node

| Property | Value |
|----------|-------|
| **File** | `core/nodes/planner.py` |
| **Function** | `planner_node(state: GraphState) -> dict[str, Any]` |
| **Imports** | `json`, `logging`, `typing.Any`, `langchain_core.messages.HumanMessage`, `config.llm_config.get_llm_client`, `core.prompts.planner_prompts.PLANNER_PROMPT`, `models.schemas.PlannerOutput`, `models.state.GraphState` |

**Behavior (Phase 4 — LLM-Driven):**
- Formats `PLANNER_PROMPT` with the full schema context (JSON) and user query
- Invokes the Groq LLM with `with_structured_output(PlannerOutput)` to produce a Pydantic-validated response
- Extracts `table_names`, `reasoning`, and `required_joins` from the structured output
- **Fallback**: If the LLM call fails, defaults to using all tables with a generic reasoning message

**State Reads:** `user_query`, `db_schema_context`
**State Writes:** `planner_output`

---

### 5.3 Analyst Node

| Property | Value |
|----------|-------|
| **File** | `core/nodes/analyst.py` |
| **Function** | `analyst_node(state: GraphState) -> dict[str, Any]` |
| **Imports** | `json`, `logging`, `typing.Any`, `langchain_core.messages.HumanMessage`, `config.llm_config.get_llm_client`, `core.prompts.analyst_prompts.ANALYST_PROMPT`, `models.state.GraphState` |

**Behavior (Phase 4 — LLM-Driven):**
- Formats `ANALYST_PROMPT` with schema context, planner output (table names, reasoning, joins), and user query
- Uses standard `llm.invoke()` (not structured output) since the output is raw SQL text
- Strips markdown code fences (` ```sql ... ``` `) if the LLM wraps the output
- The prompt explicitly forbids data-mutation keywords (`INSERT`, `UPDATE`, `DROP`, `ALTER`, `TRUNCATE`, `CREATE`, `DELETE`)

**State Reads:** `user_query`, `db_schema_context`, `planner_output`
**State Writes:** `generated_sql`

---

### 5.4 Validator Node

| Property | Value |
|----------|-------|
| **File** | `core/nodes/validate.py` |
| **Function** | `validate_node(state: GraphState) -> dict[str, Any]` |
| **Imports** | `logging`, `typing.Any`, `models.state.GraphState`, `tools.analyst_read_tools.validate_sql_syntax` |

**Behavior (Deterministic — No LLM):**
- Calls `validate_sql_syntax(sql)` to tokenize the SQL and check for dangerous keywords (`DROP`, `DELETE`, `UPDATE`, `ALTER`, `TRUNCATE`, `CREATE`, `INSERT`)
- Handles empty SQL: returns `is_sql_valid=False` with an informative error message
- On success: returns `is_sql_valid=True`, **clears** the error field to prevent stale state
- On failure: returns `is_sql_valid=False`, sets descriptive `error` message

**State Reads:** `generated_sql`
**State Writes:** `is_sql_valid`, `error`

---

### 5.5 Executor Node

| Property | Value |
|----------|-------|
| **File** | `core/nodes/execute.py` |
| **Function** | `execute_node(state: GraphState) -> dict[str, Any]` |
| **Imports** | `logging`, `typing.Any`, `models.state.GraphState`, `tools.analyst_read_tools.execute_sql_query` |

**Behavior (Phase 4 — Real SQL Execution):**
- Reads `connection_uri` from state — returns an error if missing
- Calls `execute_sql_query(sql, uri)` which creates a SQLAlchemy engine and executes the query via `text()`
- Checks for error results: if `results[0]` contains an `"error"` key, propagates the error to the Speaker node
- On success: returns `db_results` as a list of row dicts

**State Reads:** `generated_sql`, `connection_uri`
**State Writes:** `db_results`, `error` (on failure)

---

### 5.6 Speaker Node

| Property | Value |
|----------|-------|
| **File** | `core/nodes/speaker.py` |
| **Function** | `speaker_node(state: GraphState) -> dict[str, Any]` |
| **Imports** | `json`, `logging`, `typing.Any`, `langchain_core.messages.HumanMessage`, `config.llm_config.get_llm_client`, `core.prompts.speaker_prompts.SPEAKER_ERROR_PROMPT, SPEAKER_PROMPT`, `models.schemas.SpeakerOutput`, `models.state.GraphState` |

**Behavior (Phase 4 — LLM-Driven):**
1. **Error flow:** If `error` is set → invokes LLM with `SPEAKER_ERROR_PROMPT` to produce a user-friendly error message
2. **Pre-set response:** If `final_response` already exists (guardrail out-of-scope) → preserves it
3. **Normal flow:** Invokes LLM with `SPEAKER_PROMPT` to summarize `db_results` into a conversational answer
- Uses `with_structured_output(SpeakerOutput)` for all LLM paths
- Temperature: 0.4 (conversational persona)
- **Fallback**: On LLM failure, generates a basic response with raw results

**State Reads:** `error`, `final_response`, `user_query`, `db_results`
**State Writes:** `final_response`

---

## 6. Routing Functions (`core/graph.py`)

### `_guardrail_router(state: GraphState) -> str`

**Conditional edge** after the Guardrail node.

```python
if state.get("is_in_scope", True):
    return "planner"    # → continue to planning
return "speaker"        # → skip to speaker (rejection)
```

- **Default behavior:** If `is_in_scope` is missing, defaults to `True` (fail-open)
- **Path map:** `{"planner": "planner", "speaker": "speaker"}`

### `_validation_router(state: GraphState) -> str`

**Conditional edge** after the Validator node.

```python
if state.get("is_sql_valid", False):
    return "executor"   # → execute the SQL
return "speaker"        # → skip to speaker (error)
```

- **Default behavior:** If `is_sql_valid` is missing, defaults to `False` (fail-closed)
- **Path map:** `{"executor": "executor", "speaker": "speaker"}`

### Graph Assembly (`build_graph()`)

```python
workflow = StateGraph(GraphState)

# Register 6 nodes
workflow.add_node("guardrail", guardrail_node)
workflow.add_node("planner", planner_node)
workflow.add_node("analyst", analyst_node)
workflow.add_node("validator", validate_node)
workflow.add_node("executor", execute_node)
workflow.add_node("speaker", speaker_node)

# Edges
START → guardrail
guardrail →(conditional)→ planner | speaker
planner → analyst
analyst → validator
validator →(conditional)→ executor | speaker
executor → speaker
speaker → END
```

The compiled graph is exposed as a module-level `app` variable: `app = build_graph()`.

---

## 7. Configuration Layer (`config/`)

### 7.1 `config/llm_config.py` — LLM Client Factory

**Function:** `get_llm_client(persona, temperature, max_tokens) -> ChatGroq`

Returns a `ChatGroq` client configured for the given node persona. The model name is read from `GROQ_MODEL_NAME` environment variable (default: `llama-3.3-70b-versatile`).

| Persona | Default Temperature | Used By |
|---------|-------------------|---------|
| `analyst` | 0.0 | Analyst node |
| `planner` | 0.0 | Planner node |
| `guardrail` | 0.0 | Guardrail node |
| `speaker` | 0.4 | Speaker node |
| `init` | 0.2 | Schema table descriptions |

### 7.2 `config/observability.py` — Langfuse Observability (v3 SDK)

Provides three functions following Langfuse v3 best practices:

| Function | Returns | Purpose |
|----------|---------|---------|
| `init_langfuse()` | `bool` | One-time singleton initializer (called at app startup in `main.py`) |
| `get_langfuse_handler()` | `CallbackHandler \| None` | Returns the LangChain callback handler for tracing |
| `get_langfuse_client()` | `Langfuse \| None` | Returns the Langfuse singleton client |

**Architecture:** The `CallbackHandler` is passed **once** at `graph_app.invoke()` level in `ui/chat.py`. LangGraph automatically propagates callbacks to all LLM calls in all nodes — resulting in **one trace per query** with all 6 nodes as nested spans.

**Graceful fallback:** If Langfuse credentials are missing, all functions return `None` and the pipeline runs without tracing.

**Import path:** Uses `from langfuse.langchain import CallbackHandler` (v3 SDK), not the deprecated `langfuse.callback`.

---

## 8. Prompt Management (`core/prompts/`)

Structured prompt templates separated from node execution logic.

| File | Prompt Constant | Used By | Purpose |
|------|----------------|---------|---------|
| `init_prompts.py` | `INIT_TABLE_DESCRIPTION_PROMPT` | `tools/init_tools.py` | Generate one-sentence table descriptions during schema extraction |
| `guardrail_prompts.py` | `GUARDRAIL_SCOPE_PROMPT` | Guardrail node | Classify queries as `IN_SCOPE` or `OUT_OF_SCOPE` |
| `planner_prompts.py` | `PLANNER_PROMPT` | Planner node | Identify relevant tables, reasoning, and required joins |
| `analyst_prompts.py` | `ANALYST_PROMPT` | Analyst node | Generate SELECT SQL with safety constraints |
| `speaker_prompts.py` | `SPEAKER_PROMPT`, `SPEAKER_ERROR_PROMPT` | Speaker node | Summarize results / format error messages |

**Safety enforcement:** The `ANALYST_PROMPT` explicitly forbids data-mutation keywords and instructs the LLM to generate only `SELECT` queries.

---

## 9. Tools Directory

### 9.1 `tools/init_tools.py` — Database Schema Extraction with LLM Descriptions

**Status:** ✅ Real implementation (SQLAlchemy + LLM-powered)

#### `extract_database_schema(uri: str) -> dict[str, Any]`

Introspects a live database and returns a rich schema dictionary. For each table:
- `columns` — name, type, nullable, autoincrement
- `primary_keys` — list of PK column names
- `foreign_keys` — list of `{column, referred_table, referred_column}`
- `sample_rows` — up to 3 rows (binary values replaced with `<Binary Data>`)
- `description` — **LLM-generated** one-sentence description via `_generate_table_description()`

#### `_generate_table_description(table_name, table_info) -> str`

Uses the Groq LLM (`persona="init"`, temperature=0.2) to generate a descriptive one-sentence summary of a table based on its columns, keys, and sample rows. Falls back to a generic placeholder on LLM failure.

#### Helper Functions

| Function | Signature | Purpose |
|----------|-----------|---------|
| `_is_binary_column` | `(col_type_str: str) -> bool` | Checks if a column type is binary (BLOB, BYTEA, etc.) |
| `_sanitize_row` | `(row: dict, binary_columns: set) -> dict` | Replaces binary field values with `<Binary Data>` placeholder |
| `_fetch_sample_rows` | `(engine, table_name, binary_columns, limit=3) -> list[dict]` | Fetches sample rows with dialect-aware quoting and binary sanitization |

#### Constants

- `_BINARY_TYPE_NAMES`: Set of binary type strings covering SQLite, PostgreSQL, MySQL, Oracle, and legacy SQL Server dialects

---

### 9.2 `tools/analyst_read_tools.py` — SQL Validation & Real Execution

**Status:** ✅ Real implementation (Phase 4)

#### `validate_sql_syntax(sql_query: str) -> bool`

Safety-gate that tokenizes the SQL and checks for dangerous keywords.

- **`_DANGEROUS_KEYWORDS`:** `{"DROP", "DELETE", "UPDATE", "ALTER", "TRUNCATE", "CREATE", "INSERT"}`
- Returns `False` if any token matches a dangerous keyword
- Returns `True` otherwise

#### `execute_sql_query(sql_query: str, uri: str) -> list[dict[str, Any]]`

Executes a SELECT query against a live database using SQLAlchemy.

- Creates an engine with `create_engine(uri)`
- Executes the query via `text(sql_query)` for safe parameterized execution
- Returns rows as a list of dicts on success
- Returns `[{"error": "<message>"}]` on failure (graceful error propagation)
- Disposes the engine after each execution

---

### 9.3 `tools/analyst_create_tools.py` — INSERT/CREATE Placeholders

| Function | Signature | Status |
|----------|-----------|--------|
| `validate_insert_query` | `(sql_query: str) -> bool` | Stub (Phase 5) |
| `execute_insert_query` | `(sql_query: str, uri: str) -> dict[str, Any]` | Stub (Phase 5) |

---

### 9.4 `tools/analyst_update_tools.py` — UPDATE Placeholders

| Function | Signature | Status |
|----------|-----------|--------|
| `validate_update_query` | `(sql_query: str) -> bool` | Stub (Phase 6) |
| `execute_update_query` | `(sql_query: str, uri: str) -> dict[str, Any]` | Stub (Phase 6) |

---

### 9.5 `tools/analyst_delete_tools.py` — DELETE Placeholders

| Function | Signature | Status |
|----------|-----------|--------|
| `validate_delete_query` | `(sql_query: str) -> bool` | Stub (Phase 7) |
| `execute_delete_query` | `(sql_query: str, uri: str) -> dict[str, Any]` | Stub (Phase 7) |

---

### 9.6 `tools/planner_tools.py` — Planner Utilities

| Function | Signature | Status |
|----------|-----------|--------|
| `summarize_schema_for_planner` | `(schema: dict[str, Any]) -> str` | Stub (Phase 5) |
| `score_table_relevance` | `(query: str, table_name: str, table_info: dict[str, Any]) -> float` | Stub (Phase 5) |

---

### 9.7 `tools/speaker_tools.py` — Speaker Formatting

| Function | Signature | Status |
|----------|-----------|--------|
| `format_results_as_markdown_table` | `(db_results: list[dict[str, Any]]) -> str` | Stub (Phase 5) |
| `detect_visualization_type` | `(query: str, db_results: list[dict[str, Any]]) -> str` | Stub (Phase 5) |

---

## 10. UI Layer (`ui/`)

### 10.1 `main.py` — Entry Point

- Calls `init_langfuse()` to initialize the Langfuse singleton **before** any tracing calls
- Sets Streamlit page config (`page_title`, `page_icon`, `layout="wide"`)
- Injects custom CSS via `inject_custom_css()`
- Initializes session state: `messages` (list), `connected` (bool)
- Renders sidebar (`render_sidebar()`) and chat interface (`render_chat_interface()`)

### 10.2 `ui/sidebar.py` — Database Connection Sidebar

**Function:** `render_sidebar()`

| Feature | Implementation |
|---------|----------------|
| **Engine selector** | `st.selectbox` — PostgreSQL or MySQL |
| **Input mode toggle** | `st.radio` — "Connection String (URI)" or "Individual Fields" |
| **Connection form** | `st.form` with dynamic fields based on input mode |
| **Form validation** | Checks for empty URI, empty host, non-numeric port, empty user, empty dbname |
| **Real connection** | `extract_database_schema(uri)` — SQLAlchemy introspection + LLM table descriptions |
| **URI construction** | `_build_connection_uri()` — URL-encodes credentials, builds `postgresql+psycopg2://` or `mysql+pymysql://` |
| **Disconnect** | Clears `connected`, `connection_uri`, `connected_engine`, `db_schema_context` from session state |
| **Status badge** | `🟢 Connected — {engine}` (green) or `🔴 Disconnected` (red) pill badge |

### 10.3 `ui/chat.py` — Chat Interface (Langfuse-Traced)

**Function:** `render_chat_interface()`

| State | Behavior |
|-------|----------|
| **Disconnected** | Renders welcome card with 3-step instructions, disabled chat input |
| **Connected** | Replays chat history, active chat input |

**On user message:**
1. Appends to `st.session_state.messages` and displays
2. Opens `st.chat_message("assistant")` with `st.status()` progress indicator
3. Displays step-by-step progress (🛡️ → 📝 → 🔍 → ✅ → ⚡ → 🗣️)
4. Builds LangGraph config with Langfuse callbacks + metadata:
   - `run_name`: `"dbllm-query"` (descriptive trace name)
   - `langfuse_session_id`: UUID per browser session (conversation grouping)
   - `langfuse_tags`: `["dbllm", "text-to-sql"]` (dashboard filtering)
5. Invokes `graph_app.invoke({...}, config=graph_config)` — callbacks auto-propagate to all nodes
6. Extracts `final_response`, `scenario_type`, `db_results` from result
7. Calls `_render_result()` to display appropriate output
8. Persists assistant message with metadata for replay

#### `_render_result(scenario_type, db_results, final_response)`

| `scenario_type` | Rendering |
|-----------------|-----------|
| `"table"` | `st.markdown()` + `st.dataframe()` |
| `"chart"` | `st.markdown()` + `st.bar_chart(x="grade", y="count")` |
| `"normal"` / `"out_of_scope"` | `st.markdown()` only |

### 10.4 `ui/styles.py` — Custom CSS

**Function:** `inject_custom_css()`

Injects a `<style>` block with:

| Element | Styling |
|---------|---------|
| **Font** | Inter (Google Fonts) — weights 300–700 |
| **Sidebar** | Dark gradient (`#0f1729` → `#1a2742`), light text |
| **Connect button** | Purple gradient (`#6366f1` → `#8b5cf6`), glow shadow, hover lift |
| **Disconnect button** | Red tint, secondary style |
| **Status badge** | Pill-shaped, green (connected) or red (disconnected) |
| **Main header** | Centered, gradient text (`#6366f1` → `#a78bfa` → `#c084fc`) |
| **Welcome card** | Glassmorphic card, gradient border, step pills |
| **Chat bubbles** | Rounded, blur backdrop, subtle border |
| **Info boxes** | Indigo-tinted background for sidebar hints |
| **Branding** | Hides Streamlit menu, footer, and header |

---

## 11. Observability Architecture

### Langfuse v3 Integration

```
main.py                          →  init_langfuse()  (singleton at startup)
ui/chat.py                       →  get_langfuse_handler()  (per-query handler)
                                     ↓
graph_app.invoke(                    config={"callbacks": [handler],
    input_state,                             "run_name": "dbllm-query",
    config=graph_config              ←       "metadata": {session_id, tags}}
)
    ↓  (auto-propagates to all nodes)
    guardrail.llm.invoke()           →  traced as nested span
    planner.llm.invoke()             →  traced as nested span
    analyst.llm.invoke()             →  traced as nested span
    speaker.llm.invoke()             →  traced as nested span
```

**Result:** One Langfuse trace per query containing all LLM calls as nested spans.

### Trace Metadata

| Field | Value | Purpose |
|-------|-------|---------|
| `run_name` | `"dbllm-query"` | Descriptive trace name in Langfuse UI |
| `langfuse_session_id` | UUID per browser session | Groups conversation turns in Sessions view |
| `langfuse_tags` | `["dbllm", "text-to-sql"]` | Dashboard filtering |

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `LANGFUSE_PUBLIC_KEY` | Langfuse public API key | — (tracing disabled if missing) |
| `LANGFUSE_SECRET_KEY` | Langfuse secret API key | — (tracing disabled if missing) |
| `LANGFUSE_BASE_URL` | Langfuse host URL | `https://us.cloud.langfuse.com` |

---

## 12. Dependencies

Key libraries from `pyproject.toml`:

| Library | Version | Purpose |
|---------|---------|---------|
| `streamlit` | 1.58.0 | Web UI framework |
| `langchain` | 1.3.9 | LLM orchestration framework |
| `langchain-core` | 1.4.7 | Core LangChain abstractions |
| `langchain-groq` | 1.1.3 | Groq LLM integration |
| `langgraph` | 1.2.5 | State graph pipeline framework |
| `langgraph-checkpoint` | 4.1.1 | Graph state checkpointing |
| `langgraph-prebuilt` | 1.1.0 | Prebuilt LangGraph components |
| `langfuse` | 4.7.1 | LLM observability & tracing (v3 SDK) |
| `sqlalchemy` | 2.0.51 | Database abstraction & introspection |
| `pydantic` | 2.13.4 | Data validation & structured outputs |
| `pandas` | 3.0.3 | DataFrame operations for table/chart rendering |
| `psycopg2-binary` | 2.9.12 | PostgreSQL driver |
| `pymysql` | 1.2.0 | MySQL driver |
| `groq` | 0.37.1 | Groq Python SDK |
| `python-dotenv` | 1.2.2 | Environment variable loading |

---

## 13. Middleware & Stub Packages

| Package | Current State | Planned Purpose |
|---------|--------------|-----------------|
| `middleware/` | Empty `__init__.py` | Human-in-the-Loop (HITL) interventions, summarization middleware, scope-checking logic |
| `mocks/` | Static mock data (Phase 3 legacy) | Retained for reference; no longer used in the active pipeline |
