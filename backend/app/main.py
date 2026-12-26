"""FastAPI application entrypoint and dependency composition root."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import documents, evaluation, health, research, settings as settings_api
from app.core.config import Settings, get_settings
from app.core.database import AppDatabase
from app.core.logging import configure_logging
from app.core.sample_data import seed_enterprise_database
from app.guardrails.rate_limit import RateLimitMiddleware
from app.memory.episodic_memory import EpisodicMemory
from app.rag.embeddings import SentenceTransformerEmbeddingProvider
from app.rag.pipeline import RAGPipeline
from app.rag.vector_store import create_vector_store
from app.services.research_manager import ResearchManager
from app.tools.registry import ToolRegistry
from app.tools.sql_tool import ReadOnlySQLTool
from app.tools.vector_search import VectorSearchTool
from app.tools.web_search import WebSearchTool

logger = logging.getLogger(__name__)


def create_app(settings_override: Settings | None = None) -> FastAPI:
    settings = settings_override or get_settings()
    configure_logging(
        level=settings.log_level,
        extra_secrets=(
            settings.gemini_api_key,
            settings.openai_api_key,
            settings.tavily_api_key,
        ),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info("Starting %s (%s)", settings.app_name, settings.app_env)
        settings.ensure_directories()
        seed_enterprise_database(settings.enterprise_db_path)

        db = AppDatabase(settings.app_db_path)
        # Apply persisted non-secret runtime setting overrides
        persisted = db.load_runtime_settings()
        for key, val in persisted.items():
            if hasattr(settings, key) and "key" not in key:
                try:
                    setattr(settings, key, val)
                except Exception:
                    pass

        embedding_provider = SentenceTransformerEmbeddingProvider(settings.embedding_model)
        vector_store = create_vector_store(
            provider=settings.vector_store_provider,
            chroma_persist_dir=settings.chroma_persist_dir,
            sqlite_db_path=settings.vector_db_path,
        )
        settings.vector_store_provider = vector_store.provider_name  # type: ignore[assignment]
        rag_pipeline = RAGPipeline(
            embedding_provider=embedding_provider,
            vector_store=vector_store,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
        episodic_memory = EpisodicMemory(
            db=db,
            embedding_provider=embedding_provider,
            vector_store=vector_store,
            staleness_days=settings.episodic_staleness_days,
        )

        web_tool = WebSearchTool(
            provider=settings.search_provider,
            tavily_api_key=settings.tavily_api_key,
            default_max_results=settings.web_search_max_results,
            timeout_seconds=settings.web_search_timeout_seconds,
        )
        vector_tool = VectorSearchTool(
            rag_pipeline=rag_pipeline,
            default_top_k=settings.rag_top_k,
            min_relevance=settings.rag_min_relevance,
        )
        sql_tool = ReadOnlySQLTool(
            db_path=settings.enterprise_db_path,
            max_rows=settings.sql_max_rows,
            timeout_seconds=settings.sql_timeout_seconds,
        )
        tool_registry = ToolRegistry([web_tool, vector_tool, sql_tool])

        research_manager = ResearchManager(
            db=db,
            settings=settings,
            tool_registry=tool_registry,
            episodic_memory=episodic_memory,
            sql_tool=sql_tool,
        )

        app.state.settings = settings
        app.state.db = db
        app.state.embedding_provider = embedding_provider
        app.state.vector_store = vector_store
        app.state.rag_pipeline = rag_pipeline
        app.state.episodic_memory = episodic_memory
        app.state.sql_tool = sql_tool
        app.state.tool_registry = tool_registry
        app.state.research_manager = research_manager

        yield

        logger.info("Shutting down %s", settings.app_name)
        await research_manager.shutdown()

    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="Autonomous Enterprise Research & Intelligence System powered by Plan-and-Solve + ReAct, ChromaDB RAG, and Read-Only SQL.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )
    app.add_middleware(
        RateLimitMiddleware,
        requests_per_minute=settings.rate_limit_per_minute,
    )

    app.include_router(health.router)
    app.include_router(research.router)
    app.include_router(documents.router)
    app.include_router(evaluation.router)
    app.include_router(settings_api.router)

    return app


app = create_app()
