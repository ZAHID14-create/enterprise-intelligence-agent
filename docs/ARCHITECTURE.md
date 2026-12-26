# Enterprise Intelligence Agent (EIA) — Technical Architecture

## 1. System Overview

EIA is an autonomous, full-stack enterprise research and intelligence platform built on a **Plan-and-Solve + ReAct** cognitive architecture. Given a complex natural-language research goal, it decomposes the goal into a dependency-ordered investigation plan, executes subtasks dynamically across three isolated tools (Web Search, Internal Vector Search, Read-Only SQL), verifies factual claims against retrieved evidence, persists reusable findings in episodic memory, and streams real-time execution summaries over Server-Sent Events (SSE) to a React enterprise SaaS dashboard.

```mermaid
flowchart TD
    UI["React + Vite + Tailwind SaaS UI"] -->|REST + SSE| API["FastAPI Backend"]
    API --> GR["Guardrails (Rate Limit, Input, Injection, File)"]
    API --> RM["Research Manager (Async Tasks & Cancel Tokens)"]
    RM --> ORC["Agent Orchestrator"]

    subgraph Agent["Cognitive Agent Layer"]
        ORC --> MEM["Memory Layer (Working + Episodic)"]
        ORC --> PLN["Planner (Plan-and-Solve, Pydantic Schema)"]
        ORC --> EXE["ReAct Executor (Bounded Retries & Fallback)"]
        ORC --> VER["Fact Verifier & Citation Engine"]
        ORC --> SYN["Intelligence Dossier Synthesizer & PDF Export"]
    end

    subgraph Tools["Isolated Tool Layer"]
        T1["Web Search (Tavily / DuckDuckGo)"]
        T2["Vector Search (RAG Pipeline)"]
        T3["SQL Tool (SQLite + sqlparse SELECT-only)"]
    end

    EXE --> T1
    EXE --> T2
    EXE --> T3

    subgraph Data["Persistent Storage Layer"]
        T2 --> CHROMA["ChromaDB Vector Store"]
        MEM --> CHROMA
        MEM --> DB["SQLite App DB (app_state.db)"]
        T3 --> EDB["SQLite Enterprise DB (enterprise_data.db)"]
        SYN --> DB
    end

    subgraph Eval["Evaluation Layer"]
        EV["Evaluation Runner (Ragas / Evidence-Grounding)"]
        EV --> DB
    end
```

## 2. Core Layers

| Layer | Location | Responsibilities |
|---|---|---|
| API & Streaming | `backend/app/api/` | REST endpoints, SSE event streaming, Pydantic validation, CORS, error handling |
| Guardrails | `backend/app/guardrails/` | Prompt injection detection, untrusted data isolation, SQL AST validation, upload validation, rate limiting |
| LLM Abstraction | `backend/app/llm/` | Provider-agnostic `LLMClient` for Gemini and OpenAI/compatible APIs, hardened system prompts |
| RAG Pipeline | `backend/app/rag/` | PDF/Markdown/HTML extraction, cleaning, recursive chunking, Sentence Transformers embeddings, ChromaDB storage & semantic retrieval |
| Tools | `backend/app/tools/` | Independent Web Search, Vector Search, and Read-Only SQL tools with timeouts and bounded retries |
| Agent Engine | `backend/app/agent/` | Planner, ReAct executor with self-correction, claim verifier with inline citations, 15-section dossier synthesizer |
| Memory | `backend/app/memory/` | Sliding-window working memory + persistent vector-indexed episodic memory with staleness awareness |
| Evaluation | `backend/app/evaluation/` | Automated faithfulness, answer relevance, context precision & recall evaluation with JSON/Markdown reports |
| Frontend UI | `frontend/src/` | React 18/19 + Vite + Tailwind + Recharts + Lucide navy/white SaaS platform across 6 views |

## 3. Cognitive Execution Lifecycle

1. **Goal Ingestion & Guardrails**: Validate input length, screen for prompt injection attempts, normalize research mode (`standard`, `deep`, `quick`).
2. **Episodic Memory Recall**: Query historical verified findings via semantic search and tag age/staleness metadata so outdated findings are never treated as current facts.
3. **Plan-and-Solve Decomposition**: Produce a Pydantic-validated `ResearchPlan` containing subtasks, dependencies, priorities, suggested tools, and completion criteria.
4. **ReAct Execution Loop**:
   - Select ready subtasks respecting dependency order and priority.
   - Choose the best tool (`web_search`, `vector_search`, `sql_query`).
   - Run tool with bounded timeout and retry policy; fall back to alternative tool if one fails.
   - Evaluate observation, record evidence in working memory, detect gaps, and decide whether follow-up investigation is warranted.
   - Enforce `max_iterations`, `max_execution_seconds`, `max_tool_retries`, insufficient-evidence stop, and cancellation token checks.
5. **Fact Verification & Citation Mapping**:
   - Map claims to retrieved source IDs (`[Source N]`).
   - Require URLs for web claims and `(document_name, chunk_id)` for internal document claims.
   - Flag unsupported claims, low-confidence findings, and conflicting evidence across sources.
6. **Dossier Synthesis & Persistence**:
   - Generate the 15-section Intelligence Dossier.
   - Persist investigation state, sources, claims, and reusable episodic memories.
   - Stream concise progress summaries (never private chain-of-thought) via SSE.

## 4. Security Boundaries

- **Prompt Injection Defense**: All retrieved web snippets, uploaded documents, and SQL outputs are wrapped in explicit untrusted-data XML tags (`<untrusted_data source="...">...</untrusted_data>`) with heuristic injection scanning before entering prompts.
- **SQL Safety**: `sqlparse` validation enforces a single `SELECT` statement, blocks DDL/DML/PRAGMA/ATTACH/sqlite_master mutations, enforces row `LIMIT`, and runs SQLite in read-only URI mode (`?mode=ro`) with a progress-handler timeout.
- **No Arbitrary Code Execution**: No `eval`, `exec`, or shell execution tools exist in the agent tool registry.
- **File Upload Safety**: Allowlist (`.pdf`, `.md`, `.html`, `.htm`), strict file size limit, sanitized filenames, and no path traversal.
- **Secret Hygiene**: API keys live exclusively in environment variables, are redacted in logs, and are never returned by any API endpoint.

## 5. Required Dependencies & Credentials

### Runtime Dependencies
- **Python 3.11+**: `fastapi`, `uvicorn`, `pydantic`, `pydantic-settings`, `python-multipart`, `httpx`, `sqlparse`, `pypdf`, `beautifulsoup4`, `chromadb`, `sentence-transformers`, `reportlab`, `ddgs` / `duckduckgo-search`, `google-genai`, `openai`, `ragas`, `pytest`, `pytest-asyncio`.
- **Node 20+**: `react`, `react-dom`, `react-router-dom`, `lucide-react`, `recharts`, `tailwindcss`, `vite`.

### Environment Variables
| Variable | Required | Purpose |
|---|---|---|
| `LLM_PROVIDER` | No (default `gemini`) | `gemini` or `openai` |
| `GEMINI_API_KEY` | Yes (for live Gemini LLM) | Google Gemini API key |
| `OPENAI_API_KEY` | Yes (for live OpenAI LLM) | OpenAI (or compatible) API key |
| `SEARCH_PROVIDER` | No (default `duckduckgo`) | `tavily` or `duckduckgo` |
| `TAVILY_API_KEY` | Optional | Tavily web search API key (falls back to DuckDuckGo) |
| `EMBEDDING_MODEL` | No | Default `all-MiniLM-L6-v2` |
| `MAX_AGENT_ITERATIONS` | No | Default `12` |
| `MAX_EXECUTION_SECONDS` | No | Default `300` |
| `MAX_UPLOAD_MB` | No | Default `20` |
