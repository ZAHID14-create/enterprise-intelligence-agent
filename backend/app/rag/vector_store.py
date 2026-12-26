"""Modular vector store interface with ChromaDB primary and persistent SQLite cosine fallback."""

from __future__ import annotations

import json
import logging
import math
import os
import sqlite3
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


@dataclass
class VectorRecord:
    record_id: str
    text: str
    embedding: list[float]
    metadata: dict[str, Any]


@dataclass
class VectorHit:
    record_id: str
    text: str
    score: float  # Cosine similarity mapped to [0, 1]
    metadata: dict[str, Any]


class VectorStore(ABC):
    """Abstract vector database contract enabling ChromaDB / SQLite / FAISS substitution."""

    provider_name: str = "base"

    @abstractmethod
    def upsert(self, collection_name: str, records: list[VectorRecord]) -> None:
        raise NotImplementedError

    @abstractmethod
    def query(
        self,
        collection_name: str,
        query_embedding: list[float],
        top_k: int = 6,
        where: Optional[dict[str, Any]] = None,
    ) -> list[VectorHit]:
        raise NotImplementedError

    @abstractmethod
    def delete_where(self, collection_name: str, where: dict[str, Any]) -> None:
        raise NotImplementedError

    @abstractmethod
    def count(self, collection_name: str) -> int:
        raise NotImplementedError


def _sanitize_metadata(meta: dict[str, Any]) -> dict[str, Any]:
    """Normalize metadata to JSON/Chroma-compatible scalar values."""
    clean: dict[str, Any] = {}
    for k, v in meta.items():
        if v is None:
            continue
        if isinstance(v, (str, int, float, bool)):
            clean[k] = v
        else:
            clean[k] = str(v)
    return clean


def _matches_where(meta: dict[str, Any], where: Optional[dict[str, Any]]) -> bool:
    """Evaluate Chroma-style equality, $in, and $and metadata filters."""
    if not where:
        return True
    for key, condition in where.items():
        if key == "$and" and isinstance(condition, list):
            if not all(_matches_where(meta, clause) for clause in condition):
                return False
            continue
        actual = meta.get(key)
        if isinstance(condition, dict) and "$in" in condition:
            if actual not in condition["$in"]:
                return False
        elif actual != condition:
            return False
    return True


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))


class ChromaVectorStore(VectorStore):
    """Persistent ChromaDB vector store using cosine distance."""

    provider_name = "chromadb"

    def __init__(self, persist_dir: str) -> None:
        self.persist_dir = str(Path(persist_dir).resolve())
        Path(self.persist_dir).mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        self._client = chromadb.PersistentClient(
            path=self.persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )

    def _get_collection(self, name: str):
        return self._client.get_or_create_collection(
            name=name,
            metadata={"hnsw:space": "cosine"},
        )

    def upsert(self, collection_name: str, records: list[VectorRecord]) -> None:
        if not records:
            return
        collection = self._get_collection(collection_name)
        collection.upsert(
            ids=[r.record_id for r in records],
            documents=[r.text for r in records],
            embeddings=[r.embedding for r in records],
            metadatas=[_sanitize_metadata(r.metadata) for r in records],
        )

    def query(
        self,
        collection_name: str,
        query_embedding: list[float],
        top_k: int = 6,
        where: Optional[dict[str, Any]] = None,
    ) -> list[VectorHit]:
        collection = self._get_collection(collection_name)
        total = collection.count()
        if total == 0:
            return []
        n_results = min(max(1, top_k), total)
        kwargs: dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": n_results,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        res = collection.query(**kwargs)
        ids = (res.get("ids") or [[]])[0]
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        distances = (res.get("distances") or [[]])[0]

        hits: list[VectorHit] = []
        for rec_id, doc, meta, dist in zip(ids, docs, metas, distances):
            similarity = max(0.0, min(1.0, 1.0 - float(dist)))
            hits.append(
                VectorHit(
                    record_id=rec_id,
                    text=doc or "",
                    score=round(similarity, 4),
                    metadata=meta or {},
                )
            )
        return hits

    def delete_where(self, collection_name: str, where: dict[str, Any]) -> None:
        collection = self._get_collection(collection_name)
        if collection.count() == 0:
            return
        collection.delete(where=where)

    def count(self, collection_name: str) -> int:
        return self._get_collection(collection_name).count()


class SQLiteVectorStore(VectorStore):
    """Zero-external-DLL persistent SQLite vector store with exact cosine similarity search."""

    provider_name = "sqlite"

    def __init__(self, db_path: str) -> None:
        self.db_path = str(Path(db_path).resolve())
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS vector_records (
                    collection TEXT NOT NULL,
                    record_id TEXT NOT NULL,
                    text TEXT NOT NULL,
                    embedding_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    PRIMARY KEY (collection, record_id)
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_vec_collection ON vector_records(collection)"
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    def upsert(self, collection_name: str, records: list[VectorRecord]) -> None:
        if not records:
            return
        rows = [
            (
                collection_name,
                r.record_id,
                r.text,
                json.dumps(r.embedding),
                json.dumps(_sanitize_metadata(r.metadata)),
            )
            for r in records
        ]
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO vector_records (collection, record_id, text, embedding_json, metadata_json)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(collection, record_id) DO UPDATE SET
                    text = excluded.text,
                    embedding_json = excluded.embedding_json,
                    metadata_json = excluded.metadata_json
                """,
                rows,
            )

    def query(
        self,
        collection_name: str,
        query_embedding: list[float],
        top_k: int = 6,
        where: Optional[dict[str, Any]] = None,
    ) -> list[VectorHit]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT record_id, text, embedding_json, metadata_json FROM vector_records WHERE collection = ?",
                (collection_name,),
            ).fetchall()

        scored: list[VectorHit] = []
        for row in rows:
            meta = json.loads(row["metadata_json"])
            if not _matches_where(meta, where):
                continue
            emb = json.loads(row["embedding_json"])
            sim = _cosine_similarity(query_embedding, emb)
            scored.append(
                VectorHit(
                    record_id=row["record_id"],
                    text=row["text"],
                    score=round(sim, 4),
                    metadata=meta,
                )
            )
        scored.sort(key=lambda h: h.score, reverse=True)
        return scored[: max(1, top_k)]

    def delete_where(self, collection_name: str, where: dict[str, Any]) -> None:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT record_id, metadata_json FROM vector_records WHERE collection = ?",
                (collection_name,),
            ).fetchall()
            to_delete = [
                (collection_name, row["record_id"])
                for row in rows
                if _matches_where(json.loads(row["metadata_json"]), where)
            ]
            if to_delete:
                conn.executemany(
                    "DELETE FROM vector_records WHERE collection = ? AND record_id = ?",
                    to_delete,
                )

    def count(self, collection_name: str) -> int:
        with self._connect() as conn:
            return int(
                conn.execute(
                    "SELECT COUNT(*) FROM vector_records WHERE collection = ?",
                    (collection_name,),
                ).fetchone()[0]
            )


_chroma_import_error: Optional[str] = None


def create_vector_store(
    provider: str = "chromadb",
    chroma_persist_dir: str = "./data/chroma",
    sqlite_db_path: str = "./data/vectors.db",
) -> VectorStore:
    """Create the configured vector store, falling back to persistent SQLite if ChromaDB DLLs are blocked."""
    global _chroma_import_error
    if provider.lower() == "sqlite":
        return SQLiteVectorStore(sqlite_db_path)

    if _chroma_import_error is not None:
        return SQLiteVectorStore(sqlite_db_path)

    try:
        return ChromaVectorStore(chroma_persist_dir)
    except Exception as exc:
        _chroma_import_error = str(exc)
        logger.warning(
            "ChromaDB backend unavailable in this environment (%s). Falling back to persistent SQLiteVectorStore at %s.",
            exc,
            sqlite_db_path,
        )
        return SQLiteVectorStore(sqlite_db_path)
