"""Pydantic schemas for evaluation runs, test cases, and non-secret settings."""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class EvaluationRunRequest(BaseModel):
    use_ragas_if_available: bool = Field(default=True)
    case_ids: Optional[list[str]] = None


class EvaluationCaseResult(BaseModel):
    case_id: str
    question: str
    category: str
    generated_answer: str
    retrieved_contexts: list[str]
    expected_answer: str
    faithfulness: float = Field(ge=0.0, le=1.0)
    answer_relevance: float = Field(ge=0.0, le=1.0)
    context_precision: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    context_recall: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    notes: str = ""


class EvaluationSummaryResponse(BaseModel):
    run_id: str
    engine: str
    llm_backed: bool
    faithfulness_score: Optional[float]
    answer_relevance_score: Optional[float]
    context_precision_score: Optional[float]
    context_recall_score: Optional[float]
    overall_score: Optional[float]
    case_count: int
    results: list[EvaluationCaseResult]
    summary: str
    report_markdown: str
    created_at: str


class PublicSettingsResponse(BaseModel):
    app_name: str
    app_env: str
    llm_provider: Literal["gemini", "openai"]
    llm_configured: bool
    gemini_key_present: bool
    openai_key_present: bool
    gemini_model: str
    openai_model: str
    active_llm_model: str
    search_provider: Literal["duckduckgo", "tavily"]
    tavily_key_present: bool
    vector_store_provider: str
    embedding_model: str
    chunk_size: int
    chunk_overlap: int
    rag_top_k: int
    rag_min_relevance: float
    max_agent_iterations: int
    max_execution_seconds: int
    max_tool_retries: int
    sql_max_rows: int
    max_upload_mb: int


class SettingsUpdateRequest(BaseModel):
    llm_provider: Optional[Literal["gemini", "openai"]] = None
    gemini_model: Optional[str] = Field(default=None, min_length=2, max_length=100)
    openai_model: Optional[str] = Field(default=None, min_length=2, max_length=100)
    search_provider: Optional[Literal["duckduckgo", "tavily"]] = None
    max_agent_iterations: Optional[int] = Field(default=None, ge=1, le=40)
    max_execution_seconds: Optional[int] = Field(default=None, ge=15, le=1200)
    rag_top_k: Optional[int] = Field(default=None, ge=1, le=20)
    rag_min_relevance: Optional[float] = Field(default=None, ge=0.0, le=1.0)
