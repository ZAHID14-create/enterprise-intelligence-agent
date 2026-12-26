"""Pydantic schemas for RAG documents, chunks, and semantic search."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class DocumentInfo(BaseModel):
    document_id: str
    filename: str
    file_type: str
    file_size_bytes: int
    chunk_count: int = 0
    page_count: int = 0
    status: str
    embedding_status: str
    embedding_model: Optional[str] = None
    error_message: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=1000)
    top_k: int = Field(default=6, ge=1, le=20)
    min_relevance: float = Field(default=0.15, ge=0.0, le=1.0)
    document_ids: Optional[list[str]] = None
    file_type: Optional[str] = None


class ChunkSearchHit(BaseModel):
    document_id: str
    document_name: str
    chunk_id: str
    page_number: Optional[int] = None
    text: str
    relevance_score: float
    metadata: dict[str, Any] = Field(default_factory=dict)


class KnowledgeSearchResponse(BaseModel):
    query: str
    total_hits: int
    embedding_model: str
    results: list[ChunkSearchHit]
