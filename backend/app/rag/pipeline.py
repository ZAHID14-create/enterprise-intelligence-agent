"""End-to-end modular RAG ingestion and semantic retrieval pipeline."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

from app.rag.chunker import TextChunk, chunk_sections
from app.rag.embeddings import EmbeddingProvider
from app.rag.extractors import extract_document
from app.rag.vector_store import VectorRecord, VectorStore
from app.schemas.documents import ChunkSearchHit

logger = logging.getLogger(__name__)

KNOWLEDGE_COLLECTION = "enterprise_knowledge"


class RAGPipeline:
    """Coordinates extraction, recursive chunking, embedding, indexing, and retrieval."""

    def __init__(
        self,
        embedding_provider: EmbeddingProvider,
        vector_store: VectorStore,
        chunk_size: int = 900,
        chunk_overlap: int = 150,
        collection_name: str = KNOWLEDGE_COLLECTION,
    ) -> None:
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.collection_name = collection_name

    def ingest_file(
        self,
        document_id: str,
        filename: str,
        file_path: Path,
        file_type: str,
        extra_metadata: Optional[dict[str, Any]] = None,
    ) -> tuple[list[TextChunk], dict[str, Any]]:
        """Extract, chunk, embed, and persist a document into the vector store."""
        sections, doc_meta = extract_document(file_path, file_type)
        if not sections:
            raise ValueError(f"No readable text content could be extracted from '{filename}'.")

        base_meta = {**(extra_metadata or {}), **doc_meta}
        chunks = chunk_sections(
            sections=sections,
            document_id=document_id,
            document_name=filename,
            file_type=file_type,
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
            base_metadata=base_meta,
        )
        if not chunks:
            raise ValueError(f"Chunking produced zero chunks for '{filename}'.")

        embeddings = self.embedding_provider.embed_documents([c.text for c in chunks])
        records = [
            VectorRecord(
                record_id=chunk.chunk_id,
                text=chunk.text,
                embedding=vec,
                metadata=chunk.metadata,
            )
            for chunk, vec in zip(chunks, embeddings)
        ]
        self.vector_store.upsert(self.collection_name, records)
        logger.info("Indexed document %s (%s): %d chunks", document_id, filename, len(chunks))
        return chunks, doc_meta

    def search(
        self,
        query: str,
        top_k: int = 6,
        min_relevance: float = 0.15,
        document_ids: Optional[list[str]] = None,
        file_type: Optional[str] = None,
    ) -> list[ChunkSearchHit]:
        """Semantic similarity retrieval with threshold and metadata filtering."""
        query_vec = self.embedding_provider.embed_query(query)
        where = _build_chroma_filter(document_ids=document_ids, file_type=file_type)
        hits = self.vector_store.query(
            collection_name=self.collection_name,
            query_embedding=query_vec,
            top_k=top_k,
            where=where,
        )
        results: list[ChunkSearchHit] = []
        for hit in hits:
            if hit.score < min_relevance:
                continue
            meta = hit.metadata
            results.append(
                ChunkSearchHit(
                    document_id=str(meta.get("document_id", "")),
                    document_name=str(meta.get("document_name", "unknown")),
                    chunk_id=str(meta.get("chunk_id", hit.record_id)),
                    page_number=meta.get("page_number"),
                    text=hit.text,
                    relevance_score=hit.score,
                    metadata=meta,
                )
            )
        return results

    def delete_document(self, document_id: str) -> None:
        self.vector_store.delete_where(self.collection_name, {"document_id": document_id})

    def build_context(self, hits: list[ChunkSearchHit], max_chars: int = 8000) -> str:
        """Build attributed context text from retrieved chunks."""
        blocks: list[str] = []
        total = 0
        for hit in hits:
            page_info = f", page {hit.page_number}" if hit.page_number is not None else ""
            header = f"[Document: {hit.document_name} | Chunk: {hit.chunk_id}{page_info} | Score: {hit.relevance_score:.2f}]"
            block = f"{header}\n{hit.text}"
            if total + len(block) > max_chars and blocks:
                break
            blocks.append(block)
            total += len(block)
        return "\n\n".join(blocks)


def _build_chroma_filter(
    document_ids: Optional[list[str]] = None,
    file_type: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    clauses: list[dict[str, Any]] = []
    if document_ids:
        if len(document_ids) == 1:
            clauses.append({"document_id": document_ids[0]})
        else:
            clauses.append({"document_id": {"$in": document_ids}})
    if file_type:
        clauses.append({"file_type": file_type.lower()})

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}
