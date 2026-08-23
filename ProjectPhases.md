# 🚀 DBLLM — Implementation Phases

> Task tracker for the DBLLM development lifecycle.
> ✅ = Complete | ⬜ = Pending

---

## Phase 1: Project Setup & UI Foundation ✅

- [x] Initialize the project repository with `uv init`
- [x] Set up `.python-version` (3.12+), `pyproject.toml`, `.gitignore`
- [x] Create the directory structure: `ui/`, `core/`, `tools/`, `middleware/`, `models/`, `config/`, `mocks/`
- [x] Add `__init__.py` to all packages
- [x] Create `.env.example` with `GROQ_API_KEY`, `LANGFUSE_*` variables
- [x] Build the Streamlit frontend entry point (`main.py`)
- [x] Implement custom CSS injection (`ui/styles.py`) — Inter font, dark sidebar, gradient buttons, status badges
- [x] Implement the database connection sidebar (`ui/sidebar.py`) — engine selector, URI/fields toggle, form validation
- [x] Construct the basic chat interface layout (`ui/chat.py`) — welcome card, disabled input when disconnected
- [x] Initialize session state (`messages`, `connected`)

## Phase 2: Mock Setup & Core Implementation ✅

- [x] Define Pydantic schemas (`models/schemas.py`) — `PlannerOutput`, `SpeakerOutput`
- [x] Define LangGraph state (`models/state.py`) — `GraphState` TypedDict with all pipeline fields
- [x] Write SQLAlchemy-based schema extraction (`tools/init_tools.py`) — `extract_database_schema(uri)` with binary sanitization, sample rows, FK introspection
- [x] Write SQL validation tool (`tools/analyst_read_tools.py`) — `validate_sql_syntax()` blocking DROP/DELETE/UPDATE
- [x] Write mock query execution tool (`tools/analyst_read_tools.py`) — `execute_mock_query()`
- [x] Create mock data (`mocks/mock_data.py`) — `MOCK_SCHEMA_CONTEXT` (Students & Courses, 3 tables)
- [x] Create 4 mock scenarios: SCENARIO_NORMAL, SCENARIO_TABLE, SCENARIO_CHART, SCENARIO_OUT_OF_SCOPE
- [x] Implement `get_mock_data(query)` keyword-based scenario router
- [x] Create placeholder tool files: `analyst_create_tools.py`, `analyst_update_tools.py`, `analyst_delete_tools.py`, `planner_tools.py`, `speaker_tools.py`

## Phase 3: Architecture Integration (Mock Flow) ✅

- [x] Create `core/nodes/` package with split node architecture
- [x] Implement Guardrail Node (`core/nodes/guardrail.py`) — scope check via mock data, conditional routing
- [x] Implement Planner Node (`core/nodes/planner.py`) — mock planner output with Pydantic future-proofing
- [x] Implement Analyst Node (`core/nodes/analyst.py`) — mock SQL generation
- [x] Implement Validator Node (`core/nodes/validate.py`) — SQL safety gate using `validate_sql_syntax`
- [x] Implement Executor Node (`core/nodes/execute.py`) — mock query execution via `execute_mock_query`
- [x] Implement Speaker Node (`core/nodes/speaker.py`) — error/out-of-scope/normal response handling
- [x] Assemble LangGraph pipeline (`core/graph.py`) — `build_graph()` with `StateGraph`, conditional edges, compile
- [x] Implement guardrail routing gate (`_guardrail_router`) — routes to planner or speaker
- [x] Implement validation routing gate (`_validation_router`) — routes to executor or speaker
- [x] Integrate graph into Streamlit chat (`ui/chat.py`) — `graph_app.invoke()` with `st.status()` progress
- [x] Implement mock-bypass connection flow (`ui/sidebar.py`) — `_is_mock_credentials()` detection, `MOCK_SCHEMA_CONTEXT` loading
- [x] Add URI builder (`ui/sidebar.py`) — `_build_connection_uri()` with URL encoding
- [x] Implement result rendering (`ui/chat.py`) — `_render_result()` for table/chart/markdown based on scenario_type
- [x] Add artificial latency (`time.sleep`) to each node for realistic progress display
- [x] Flatten `tools/` directory structure (migrated from `tools/db_tools.py`)

## Phase 4: LLM Integration ✅

- [ ] Remove mock data injection from all nodes and replace with real ChatGroq LLM calls
- [ ] Implement dynamic prompting for the Planner node with structured output (PlannerOutput schema)
- [ ] Implement dynamic prompting for the Analyst node (SQL generation from planner output + schema context)
- [ ] Implement dynamic prompting for the Speaker node with structured output (SpeakerOutput schema)
- [ ] Implement LLM-based guardrail scope checking (replace keyword-based mock routing)
- [ ] Connect initialization phase to generate real one-liner table descriptions using LLM
- [ ] Integrate Langfuse callbacks for full tracing and token monitoring
- [ ] Replace `execute_mock_query` with real SQLAlchemy query execution
- [ ] Update `MODELS.md` with final model assignments and configuration
- [ ] End-to-end testing with live database + real LLM

## Phase 5: Fine-Tuning, Testing & Hardening ⬜ (partially complete – see QA report)

- [ ] Test against live PostgreSQL databases
- [ ] Test against live MySQL databases
- [ ] Handle edge cases in SQL generation (complex joins, subqueries, aggregations)
- [ ] Prompt refinement for accuracy and consistency
- [ ] Implement Human-in-the-Loop (HITL) interventions (`middleware/`)
- [ ] Implement Summarization middleware for context compression
- [ ] Implement Scope Checker middleware
- [ ] Handle SQL syntax errors gracefully with retry logic
- [ ] Performance optimization and latency reduction
- [ ] Squash production bugs and finalize MVP