"""Environment-driven application configuration with strict secret hygiene."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List, Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "Enterprise Intelligence Agent"
    app_env: str = "development"
    app_debug: bool = False
    log_level: str = "INFO"
    allowed_origins: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    # LLM Provider
    llm_provider: Literal["gemini", "openai"] = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = ""

    # Web Search Provider
    search_provider: Literal["duckduckgo", "tavily"] = "duckduckgo"
    tavily_api_key: str = ""
    web_search_max_results: int = Field(default=6, ge=1, le=15)
    web_search_timeout_seconds: int = Field(default=15, ge=3, le=60)

    # RAG & Embeddings
    vector_store_provider: Literal["chromadb", "sqlite"] = "chromadb"
    chroma_persist_dir: str = "./data/chroma"
    vector_db_path: str = "./data/vectors.db"
    embedding_provider: Literal["sentence-transformers"] = "sentence-transformers"
    embedding_model: str = "all-MiniLM-L6-v2"
    chunk_size: int = Field(default=900, ge=200, le=4000)
    chunk_overlap: int = Field(default=150, ge=0, le=1000)
    rag_top_k: int = Field(default=6, ge=1, le=20)
    rag_min_relevance: float = Field(default=0.20, ge=0.0, le=1.0)

    # Storage paths
    app_db_path: str = "./data/app_state.db"
    enterprise_db_path: str = "./data/enterprise_data.db"
    upload_dir: str = "./data/uploads"
    reports_dir: str = "./data/reports"
    eval_dir: str = "./data/evaluations"

    # Agent limits
    max_agent_iterations: int = Field(default=12, ge=1, le=40)
    max_execution_seconds: int = Field(default=300, ge=15, le=1200)
    max_tool_retries: int = Field(default=2, ge=0, le=5)
    tool_timeout_seconds: int = Field(default=20, ge=3, le=120)
    working_memory_window: int = Field(default=12, ge=4, le=50)
    episodic_staleness_days: int = Field(default=90, ge=1, le=730)

    # Guardrails & security
    max_upload_mb: int = Field(default=20, ge=1, le=100)
    sql_max_rows: int = Field(default=100, ge=1, le=1000)
    sql_timeout_seconds: int = Field(default=5, ge=1, le=30)
    rate_limit_per_minute: int = Field(default=60, ge=5, le=600)

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def llm_configured(self) -> bool:
        if self.llm_provider == "gemini":
            return bool(self.gemini_api_key.strip())
        if self.llm_provider == "openai":
            return bool(self.openai_api_key.strip())
        return False

    @property
    def active_llm_model(self) -> str:
        return self.gemini_model if self.llm_provider == "gemini" else self.openai_model

    @property
    def tavily_configured(self) -> bool:
        return bool(self.tavily_api_key.strip())

    def ensure_directories(self) -> None:
        for path_str in (
            self.chroma_persist_dir,
            self.upload_dir,
            self.reports_dir,
            self.eval_dir,
            str(Path(self.app_db_path).parent),
            str(Path(self.enterprise_db_path).parent),
        ):
            Path(path_str).mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
