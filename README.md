# Enterprise Intelligence Agent (EIA)

**Autonomous Enterprise Research & Intelligence System** — a production-oriented, full-stack agentic AI platform combining **Plan-and-Solve task decomposition**, a **ReAct autonomous execution loop**, **ChromaDB RAG**, **read-only SQLite analytics**, **live web search**, **claim-level fact verification**, **working & episodic memory**, **SSE streaming**, **PDF intelligence dossiers**, and **automated evaluation**.

---

## Architecture

```mermaid
flowchart TD
    UI["React + Vite + Tailwind SaaS UI"] -->|REST + SSE| API["FastAPI Backend"]
    API --> GR["Guardrails (Rate Limit, Injection, File, SQL)"]
    API --> RM["Research Manager (Async Tasks & Cancel Tokens)"]
    RM --> ORC["Agent Orchestrator"]

    subgraph Agent["Cognitive Agent Layer"]
        ORC --> MEM["Working + Episodic Memory"]
        ORC --> PLN["Planner (Pydantic ResearchPlan)"]
        ORC --> EXE["ReAct Executor (Retries & Fallback)"]
        ORC --> VER["Fact Verifier & Citation Auditor"]
        ORC --> SYN["15-Section Dossier Synthesizer & PDF Export"]
    end

    subgraph Tools["Isolated Tool Layer"]
        T1["Web Search (Tavily / DuckDuckGo)"]
        T2["Vector Search (ChromaDB RAG)"]
        T3["SQL Tool (Read-Only SQLite + sqlparse)"]
    end

    EXE --> T1
    EXE --> T2
    EXE --> T3
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full design specification.

---

## Key Capabilities

- **Autonomous Plan-and-Solve + ReAct Agent** (`backend/app/agent/`): Decomposes complex objectives into Pydantic-validated dependency graphs, executes subtasks dynamically across tools, evaluates observations, retries on failure, falls back to alternative tools, respects cancellation, and enforces max iterations/time limits.
- **Modular RAG Pipeline** (`backend/app/rag/`): Extracts PDF (`pypdf`), Markdown, and HTML (`BeautifulSoup`), cleans text, applies recursive chunking with provenance (`document_id`, `document_name`, `chunk_id`, `page_number`), embeds with `sentence-transformers` (`all-MiniLM-L6-v2`), and persists vectors in **ChromaDB**.
- **Three Isolated Enterprise Tools** (`backend/app/tools/`):
  1. `web_search` — Tavily API with DuckDuckGo fallback, preserving real URLs, titles, dates, and snippets.
  2. `vector_search` — Internal knowledge base semantic retrieval with scores and chunk IDs.
  3. `sql_query` — Read-only SQLite querying validated by `sqlparse` (`SELECT`/`WITH` only, URI `?mode=ro`, row limits, timeout handler).
- **Fact Verification & Citation Engine**: Strips hallucinated `[Source N]` citations, downgrades claims lacking valid retrieved evidence, surfaces conflicts and missing data gaps, and links inline citations to actual sources.
- **Dual Memory Architecture**: Sliding-window `WorkingMemory` for active investigations plus persistent `EpisodicMemory` (SQLite + ChromaDB) with staleness tagging (`EPISODIC_STALENESS_DAYS`).
- **Guardrails & Security**: Prompt injection detection, `<untrusted_data>` XML boundary isolation, SQL AST validation, file upload allowlist/size/PDF magic-byte verification, API sliding-window rate limiting, and automatic secret redaction in logs. Never exposes API keys via API responses.
- **Enterprise SaaS Interface** (`frontend/`): Crisp white and navy-blue React + Vite + Tailwind + Recharts + Lucide UI with 6 views: **Overview**, **Research Workspace**, **Knowledge Base**, **Research History**, **Evaluation Center**, and **Settings**.
- **PDF Intelligence Dossier Export**: Generates downloadable navy/white executive PDF reports via ReportLab containing all dossier sections, comparative tables, verified claims, source references, and execution metadata.
- **Automated Evaluation**: Uses **Ragas** when `requirements-eval.txt` is installed and an LLM API key is configured; otherwise transparently executes real local embedding/lexical grounding metrics (`llm_backed: false`) — never fabricating scores.

---

## Project Structure

```text
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routers (health, research, documents, evaluation, settings)
│   │   ├── agent/          # Planner, ReAct executor, verifier, synthesizer, orchestrator
│   │   ├── core/           # Config, secret-redacting logging, SQLite AppDB, enterprise seed data
│   │   ├── evaluation/     # Dataset and evaluation runner (Ragas / local grounding)
│   │   ├── guardrails/     # Injection detector, SQL validator, upload validator, rate limiter
│   │   ├── llm/            # Gemini & OpenAI clients + hardened prompts
│   │   ├── memory/         # Working & episodic memory
│   │   ├── rag/            # Extractors, recursive chunker, embeddings, ChromaDB store, pipeline
│   │   ├── schemas/        # Pydantic v2 models
│   │   ├── services/       # ResearchManager (SSE pub/sub & cancel) + PDF exporter
│   │   └── tools/          # WebSearchTool, VectorSearchTool, ReadOnlySQLTool, registry
│   ├── evaluation_suite/   # Standalone evaluation CLI runner
│   ├── tests/              # Comprehensive pytest suite (unit, security, SSE, integration)
│   ├── Dockerfile
│   ├── requirements.txt
│   └── requirements-eval.txt
├── frontend/               # React + Vite + Tailwind + Recharts + Lucide UI
│   ├── Dockerfile
│   └── nginx.conf
├── sample_docs/            # Realistic sample Markdown & HTML enterprise docs for upload
├── docs/
│   ├── ARCHITECTURE.md
│   └── AWS_EC2_DEPLOYMENT.md
├── docker-compose.yml
├── .env.example
└── DEVELOPMENT_STATUS.md
```

---

## Local Setup

### 1. Configure Environment Variables

```bash
cp .env.example .env
```

Edit `.env` and set your credentials (never commit `.env`):
- `LLM_PROVIDER=gemini` with `GEMINI_API_KEY=...` **or** `LLM_PROVIDER=openai` with `OPENAI_API_KEY=...`
- Optional: `SEARCH_PROVIDER=tavily` with `TAVILY_API_KEY=...` (defaults to `duckduckgo`, which requires no key).

### 2. Run Backend (Python 3.11+)

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
# Optional for Ragas LLM-as-judge evaluation:
# pip install -r requirements-eval.txt

uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI documentation is available at `http://localhost:8000/docs`.

### 3. Run Frontend (Node 20+)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` requests to `http://localhost:8000`.

> **Windows path note:** If the repository folder name contains `&` (which interrupts `cmd.exe` `.cmd` shims inside `npm run`), launch Vite directly from `frontend/`:
> ```powershell
> node node_modules/vite/bin/vite.js dev
> node node_modules/vite/bin/vite.js build
> ```

---

## API Endpoints & Sample `curl` Commands

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | System health, configuration status (no secrets), stats |
| `GET` | `/api/overview` | Dashboard KPIs, recent activity, latest evaluation |
| `GET` | `/api/database/schema` | Permitted tables/columns in read-only SQLite DB |
| `POST` | `/api/research/start` | Launch autonomous research investigation |
| `GET` | `/api/research/{research_id}` | Fetch plan, sources, claims, events, and final dossier |
| `GET` | `/api/research/{research_id}/stream` | Server-Sent Events (SSE) live progress stream |
| `POST` | `/api/research/{research_id}/cancel` | Cooperatively cancel an active investigation |
| `GET` | `/api/research/{research_id}/export/pdf` | Download Intelligence Dossier as PDF |
| `GET` | `/api/research/history` | List past investigations |
| `POST` | `/api/documents/upload` | Upload & index PDF, Markdown, or HTML file |
| `GET` | `/api/documents` | List indexed documents & chunking metadata |
| `DELETE` | `/api/documents/{document_id}` | Remove document and its vectors |
| `POST` | `/api/knowledge/search` | Semantic vector search across internal docs |
| `POST` | `/api/evaluation/run` | Execute evaluation suite and persist JSON/MD reports |
| `GET` | `/api/evaluation/results` | Retrieve evaluation run history |
| `GET` / `PUT` | `/api/settings` | Read/update non-secret runtime settings |

```bash
# Check health
curl -s http://localhost:8000/api/health | jq .

# Upload a sample internal document
curl -s -F "file=@sample_docs/eu_fintech_vendor_review.md" \
  http://localhost:8000/api/documents/upload | jq .

# Semantic search
curl -s -X POST http://localhost:8000/api/knowledge/search \
  -H "Content-Type: application/json" \
  -d '{"query":"DORA ICT third-party risk requirements","top_k":5}' | jq .

# Start an autonomous research investigation (requires GEMINI_API_KEY or OPENAI_API_KEY)
curl -s -X POST http://localhost:8000/api/research/start \
  -H "Content-Type: application/json" \
  -d '{"goal":"Analyze the top three European fintech API providers, comparing pricing, security certifications, regulatory compliance, and enterprise integration.","mode":"standard"}' | jq .

# Stream SSE progress
curl -N http://localhost:8000/api/research/<RESEARCH_ID>/stream

# Run automated evaluation
curl -s -X POST http://localhost:8000/api/evaluation/run \
  -H "Content-Type: application/json" \
  -d '{"use_ragas_if_available":true}' | jq .
```

---

## Sample Research Queries

1. *"Analyze the top three European fintech API providers, comparing their pricing models, security certifications, regulatory compliance, and enterprise integration capabilities."*
2. *"Assess our internal fintech vendor contracts for uptime SLA performance, open risk flags, and DORA readiness gaps."*
3. *"Compare open banking PISP/AISP compliance requirements across PSD2, GDPR, and UK FCA frameworks for enterprise deployment."*

---

## Testing & Evaluation

```bash
# Run full pytest suite (unit, RAG, SQL security, guardrails, ReAct recovery, SSE, PDF)
cd backend
.venv/Scripts/python -m pytest tests -v

# Run standalone evaluation CLI (writes JSON & Markdown reports to data/evaluations/)
.venv/Scripts/python evaluation_suite/run_eval.py
```

---

## Docker & AWS EC2 Deployment

```bash
# Build and start full stack locally
cp .env.example .env
docker compose up --build
```

- Frontend (Nginx + SPA + `/api/` SSE proxy): `http://localhost`
- Backend API: `http://localhost:8000/docs`

For full production EC2 setup (Security Groups, Docker installation, Nginx HTTPS with Certbot, persistent volumes, backups, and troubleshooting), see [docs/AWS_EC2_DEPLOYMENT.md](docs/AWS_EC2_DEPLOYMENT.md).

---

## Screenshots

*Add screenshots of your running deployment under `docs/screenshots/` once live API keys are configured:*
- Overview Dashboard (`docs/screenshots/overview.png`)
- Research Workspace & Live SSE Plan (`docs/screenshots/workspace.png`)
- Final Intelligence Dossier (`docs/screenshots/dossier.png`)
- Knowledge Base & Semantic Search (`docs/screenshots/knowledge-base.png`)
- Evaluation Center (`docs/screenshots/evaluation.png`)

---

## Limitations & Future Enhancements

- **LLM Credentials Required for Live Investigations**: Autonomous planning, ReAct action selection, claim verification, and dossier synthesis require `GEMINI_API_KEY` or `OPENAI_API_KEY`.
- **Web Search Reliability**: DuckDuckGo requires no key but may rate-limit heavy traffic; Tavily (`TAVILY_API_KEY`) is recommended for production workloads.
- **Enterprise Auth & Multi-Tenancy**: Single-tenant deployment is targeted initially; future work includes OIDC/SSO authentication, RBAC per workspace, and Postgres/pgvector or managed Qdrant backends.
- **Ragas LLM-as-Judge**: Enable full LLM-backed Ragas evaluation by installing `backend/requirements-eval.txt` alongside a configured LLM API key.
