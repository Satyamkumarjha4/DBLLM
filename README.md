# DBLLM: Conversational Text-to-SQL Assistant (MVP)

## 📖 Project Overview
DBLLM is an advanced, LLM-powered tool designed to translate natural language into accurate SQL queries. For the MVP phase, this system is strictly **read-only** and supports SQL databases (PostgreSQL and MySQL). It allows users to connect to their database, securely analyzes the schema, and answers natural language questions by planning, generating, validating, and executing SQL queries.

The pipeline utilizes **LangGraph** to manage state across three specialized agent roles (Planner, Analyst, Speaker) and features strict routing, human-in-the-loop (HITL) approvals, and continuous observability via Langfuse.

---

## 🏗️ System Architecture

The system is built on a sequential node-based architecture:
1. **Initialization Phase:** Securely extracts table schemas, constraints, and 2-3 generalized sample rows to generate a privacy-safe, one-liner description for each table. 
2. **The Planner Node:** Receives the user's query and the lightweight table descriptions. Outputs a strict `Pydantic` JSON plan detailing which tables to use, required joins, and filtering conditions.
3. **The Analyst Node (Tool Loop):** A tool-calling agent that generates the SQL, passes it through a strict **Validation Edge**, executes the query against the database, and formats the output (raw data, tables, or charting structures).
4. **The Speaker Node:** Takes the raw tool outputs and translates them into a conversational, human-readable response using `Pydantic` structured outputs.

### 🛡️ Guardrails & Middleware
* **Scope Checker:** Prevents off-topic queries.
* **Human-in-the-Loop (HITL):** Pauses the graph for user approval/editing before executing SQL or when resolving table ambiguities.
* **Summarization:** Compresses tool-calling history to maintain context limits and reduce costs during follow-up questions.
* **Validation Layer:** Enforces read-only (`SELECT`) operations and checks SQL syntax before execution.

---

## 🛠️ Tech Stack
* **Frontend:** Streamlit
* **Orchestration:** LangChain, LangGraph (LCEL)
* **LLM Provider:** Groq (Utilizing Qwen-based models, e.g., Qwen 32B)
* **Observability:** Langfuse
* **Database Driver:** SQLAlchemy
* **Data Validation:** Pydantic (Output parsing), TypedDict (Graph State)

---

## 📂 Directory Structure

```text
dbllm-mvp/
├── ui/                  # Streamlit frontend, chat interface, and UI components
├── core/                # Core LangGraph setup, graph edges, and main pipeline logic
├── tools/               # DB connection, schema extraction, SQL execution, formatting
├── middleware/          # HITL, summarization, and scope-checking logic
├── models/              # Pydantic schemas (Planner/Speaker) & TypedDict (Graph State)
├── config/              # Environment variables, Langfuse setup, DB config utilities
├── mocks/               # Mock JSON responses to simulate LLM/Database outputs
├── main.py              # Application entry point
├── requirements.txt     # Python dependencies
└── README.md            # Project documentation