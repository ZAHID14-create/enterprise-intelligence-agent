"""Persistent episodic memory storing verified findings across investigations."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from app.core.database import AppDatabase
from app.rag.embeddings import EmbeddingProvider
from app.rag.vector_store import VectorRecord, VectorStore
from app.schemas.research import ClaimVerification, SourceReference

logger = logging.getLogger(__name__)

EPISODIC_COLLECTION = "episodic_memory"


class EpisodicMemory:
    """Stores reusable verified findings in SQLite + vector index with staleness flagging."""

    def __init__(
        self,
        db: AppDatabase,
        embedding_provider: EmbeddingProvider,
        vector_store: VectorStore,
        staleness_days: int = 90,
    ) -> None:
        self.db = db
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store
        self.staleness_days = staleness_days

    def store_findings(
        self,
        research_id: str,
        topic: str,
        claims: list[ClaimVerification],
        sources_by_id: dict[str, SourceReference],
    ) -> int:
        """Persist high-confidence verified claims as reusable episodic findings."""
        verified = [
            c
            for c in claims
            if c.verification_status == "verified" and c.confidence >= 0.65 and c.source_ids
        ][:8]
        if not verified:
            return 0

        texts = [f"{topic}: {c.statement}" for c in verified]
        try:
            embeddings = self.embedding_provider.embed_documents(texts)
        except Exception as exc:
            logger.warning("Could not embed episodic memories (skipping vector write): %s", exc)
            embeddings = [[] for _ in verified]

        now_iso = datetime.now(timezone.utc).isoformat()
        records: list[VectorRecord] = []
        stored = 0

        for claim, text, vec in zip(verified, texts, embeddings):
            memory_id = f"mem_{uuid.uuid4().hex[:12]}"
            refs = [
                {
                    "source_id": sid,
                    "title": sources_by_id[sid].title,
                    "url": sources_by_id[sid].url,
                    "document_name": sources_by_id[sid].document_name,
                    "chunk_id": sources_by_id[sid].chunk_id,
                    "source_type": sources_by_id[sid].source_type,
                }
                for sid in claim.source_ids
                if sid in sources_by_id
            ]
            self.db.add_episodic_memory(
                memory_id=memory_id,
                research_id=research_id,
                topic=topic[:240],
                finding=claim.statement,
                confidence=claim.confidence,
                source_refs=refs,
            )
            if vec:
                records.append(
                    VectorRecord(
                        record_id=memory_id,
                        text=text,
                        embedding=vec,
                        metadata={
                            "memory_id": memory_id,
                            "research_id": research_id,
                            "topic": topic[:160],
                            "finding": claim.statement[:500],
                            "confidence": float(claim.confidence),
                            "created_at": now_iso,
                        },
                    )
                )
            stored += 1

        if records:
            try:
                self.vector_store.upsert(EPISODIC_COLLECTION, records)
            except Exception as exc:
                logger.warning("Failed to upsert episodic vectors: %s", exc)

        return stored

    def recall(
        self, query: str, top_k: int = 4, min_relevance: float = 0.35
    ) -> list[dict[str, Any]]:
        """Retrieve relevant historical findings and flag stale items clearly."""
        try:
            q_vec = self.embedding_provider.embed_query(query)
            hits = self.vector_store.query(
                collection_name=EPISODIC_COLLECTION,
                query_embedding=q_vec,
                top_k=top_k,
            )
        except Exception as exc:
            logger.warning("Episodic recall unavailable: %s", exc)
            return []

        now = datetime.now(timezone.utc)
        recalled: list[dict[str, Any]] = []
        for hit in hits:
            if hit.score < min_relevance:
                continue
            created_str = str(hit.metadata.get("created_at", ""))
            is_stale = False
            age_days = 0
            if created_str:
                try:
                    created_dt = datetime.fromisoformat(created_str.replace("Z", "+00:00"))
                    age_days = max(0, (now - created_dt).days)
                    is_stale = age_days >= self.staleness_days
                except ValueError:
                    is_stale = True
            recalled.append(
                {
                    "memory_id": hit.record_id,
                    "research_id": hit.metadata.get("research_id"),
                    "topic": hit.metadata.get("topic", ""),
                    "finding": hit.metadata.get("finding", hit.text),
                    "confidence": hit.metadata.get("confidence", 0.7),
                    "relevance_score": hit.score,
                    "created_at": created_str,
                    "age_days": age_days,
                    "is_stale": is_stale,
                }
            )
        return recalled
