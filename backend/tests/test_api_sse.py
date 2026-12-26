"""End-to-end API, SSE streaming, document upload, PDF export, and evaluation tests."""

from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient

from app.main import create_app
from app.rag.pipeline import RAGPipeline
from app.memory.episodic_memory import EpisodicMemory
from app.tools.vector_search import VectorSearchTool
from tests.conftest import ScriptedMockLLM


def test_api_health_docs_search_eval_and_settings(temp_env):
    app = create_app(settings_override=temp_env["settings"])
    with TestClient(app) as client:
        # Inject offline deterministic embedder so tests run fast with zero network
        rag = RAGPipeline(
            embedding_provider=temp_env["embedder"],
            vector_store=temp_env["vector_store"],
        )
        app.state.embedding_provider = temp_env["embedder"]
        app.state.rag_pipeline = rag
        app.state.episodic_memory = EpisodicMemory(
            db=app.state.db,
            embedding_provider=temp_env["embedder"],
            vector_store=temp_env["vector_store"],
        )
        app.state.research_manager.episodic_memory = app.state.episodic_memory
        app.state.tool_registry.register(VectorSearchTool(rag))

        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "healthy"
        assert r.json()["llm_configured"] is False

        # Settings must NEVER leak secret keys
        s = client.get("/api/settings")
        assert s.status_code == 200
        assert "gemini_api_key" not in s.json()
        assert "openai_api_key" not in s.json()

        # Upload Markdown doc
        upload = client.post(
            "/api/documents/upload",
            files={"file": ("memo.md", b"# Security\nTrueLayer maintains ISO 27001 and FCA PSD2 authorization.", "text/markdown")},
        )
        assert upload.status_code == 200
        doc_id = upload.json()["document_id"]
        assert upload.json()["status"] == "indexed"
        assert upload.json()["chunk_count"] >= 1

        # Semantic search
        search = client.post(
            "/api/knowledge/search",
            json={"query": "TrueLayer ISO 27001 PSD2", "top_k": 3, "min_relevance": 0.05},
        )
        assert search.status_code == 200
        assert search.json()["total_hits"] >= 1

        # Evaluation run (transparent local grounding since no LLM key in tests)
        ev = client.post("/api/evaluation/run", json={"use_ragas_if_available": False})
        assert ev.status_code == 200
        assert ev.json()["case_count"] == 4
        assert ev.json()["faithfulness_score"] > 0.5
        assert ev.json()["llm_backed"] is False

        # List evaluation results
        ev_list = client.get("/api/evaluation/results")
        assert ev_list.status_code == 200
        assert ev_list.json()["total"] == 1

        # Delete doc
        deleted = client.delete(f"/api/documents/{doc_id}")
        assert deleted.status_code == 200


async def test_full_research_workflow_sse_and_pdf_export(temp_env):
    app = create_app(settings_override=temp_env["settings"])
    with TestClient(app) as client:
        rag = RAGPipeline(
            embedding_provider=temp_env["embedder"],
            vector_store=temp_env["vector_store"],
        )
        app.state.embedding_provider = temp_env["embedder"]
        app.state.rag_pipeline = rag
        app.state.episodic_memory = EpisodicMemory(
            db=app.state.db,
            embedding_provider=temp_env["embedder"],
            vector_store=temp_env["vector_store"],
        )
        app.state.research_manager.episodic_memory = app.state.episodic_memory
        app.state.tool_registry.register(VectorSearchTool(rag))

        # Index a sample document for internal RAG tool
        client.post(
            "/api/documents/upload",
            files={"file": ("review.md", b"# Security\nAdyen ISO 27001 PCI DSS Level 1 DORA review.", "text/markdown")},
        )

        # Run via research_manager using ScriptedMockLLM
        research_id = app.state.research_manager.start_research(
            goal="Compare Adyen, Tink, and TrueLayer pricing, security certifications, and compliance.",
            mode="quick",
            llm_override=ScriptedMockLLM(),
        )
        # Wait for background task completion
        active = app.state.research_manager._active[research_id]
        await asyncio.wait_for(active.task, timeout=15.0)

        detail = client.get(f"/api/research/{research_id}")
        assert detail.status_code == 200
        data = detail.json()
        assert data["status"] == "completed"
        assert data["report"] is not None
        assert "[Source 1]" in data["report"]["executive_summary"]
        assert "[Source 999]" not in data["report"]["executive_summary"]
        assert data["source_count"] >= 1

        # SSE replay stream returns structured events
        sse = client.get(f"/api/research/{research_id}/stream")
        assert sse.status_code == 200
        assert "event: plan_created" in sse.text
        assert "event: research_completed" in sse.text

        # PDF export produces valid PDF header
        pdf = client.get(f"/api/research/{research_id}/export/pdf")
        assert pdf.status_code == 200
        assert pdf.headers["content-type"] == "application/pdf"
        assert pdf.content.startswith(b"%PDF")

        # History endpoint lists completed run
        hist = client.get("/api/research/history")
        assert hist.status_code == 200
        assert any(item["research_id"] == research_id for item in hist.json()["items"])
