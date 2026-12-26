"""Vector Search Tool querying the internal RAG knowledge base."""

from __future__ import annotations

import asyncio
from typing import Any, Optional

from app.rag.pipeline import RAGPipeline
from app.schemas.research import SourceReference
from app.tools.base import BaseTool, ToolResult


class VectorSearchTool(BaseTool):
    name = "vector_search"
    description = (
        "Searches internal uploaded enterprise documents (PDF, Markdown, HTML) stored in ChromaDB. "
        "Returns document names, chunk IDs, page numbers, relevance scores, and excerpts."
    )
    argument_hint = '{"query": "<semantic query>", "top_k": 5}'

    def __init__(
        self,
        rag_pipeline: RAGPipeline,
        default_top_k: int = 6,
        min_relevance: float = 0.15,
    ) -> None:
        self.rag_pipeline = rag_pipeline
        self.default_top_k = default_top_k
        self.min_relevance = min_relevance

    async def execute(self, **kwargs: Any) -> ToolResult:
        query = str(kwargs.get("query", "")).strip()
        if not query:
            return ToolResult(
                tool_name=self.name,
                success=False,
                summary="Vector search requires a non-empty query.",
                error="Missing 'query' argument.",
            )
        top_k = max(1, min(int(kwargs.get("top_k", self.default_top_k)), 15))
        min_rel = float(kwargs.get("min_relevance", self.min_relevance))
        document_ids: Optional[list[str]] = kwargs.get("document_ids")

        hits = await asyncio.to_thread(
            self.rag_pipeline.search,
            query=query,
            top_k=top_k,
            min_relevance=min_rel,
            document_ids=document_ids,
        )
        if not hits:
            return ToolResult(
                tool_name=self.name,
                success=True,
                summary=f"No internal document chunks matched '{query}' above threshold {min_rel:.2f}.",
                data=[],
                sources=[],
            )

        sources: list[SourceReference] = []
        serialized: list[dict[str, Any]] = []
        for idx, hit in enumerate(hits, start=1):
            sources.append(
                SourceReference(
                    source_id=f"doc_pending_{idx}",
                    source_type="document",
                    title=f"{hit.document_name} ({hit.chunk_id})",
                    document_id=hit.document_id,
                    document_name=hit.document_name,
                    chunk_id=hit.chunk_id,
                    page_number=hit.page_number,
                    snippet=hit.text[:1000],
                    relevance_score=hit.relevance_score,
                )
            )
            serialized.append(hit.model_dump())

        return ToolResult(
            tool_name=self.name,
            success=True,
            summary=f"Retrieved {len(hits)} internal document chunk(s) for '{query}'.",
            data=serialized,
            sources=sources,
        )
