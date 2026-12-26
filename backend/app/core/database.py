"""Persistent SQLite database for application state, history, documents, memory, and evaluations."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator, Optional


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS research_runs (
    research_id TEXT PRIMARY KEY,
    goal TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'standard',
    status TEXT NOT NULL DEFAULT 'pending',
    llm_provider TEXT,
    llm_model TEXT,
    plan_json TEXT,
    sources_json TEXT,
    claims_json TEXT,
    report_json TEXT,
    events_json TEXT,
    error_message TEXT,
    iteration_count INTEGER DEFAULT 0,
    source_count INTEGER DEFAULT 0,
    duration_seconds REAL DEFAULT 0.0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS documents (
    document_id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    file_type TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    file_path TEXT NOT NULL,
    chunk_count INTEGER DEFAULT 0,
    page_count INTEGER DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    embedding_status TEXT NOT NULL DEFAULT 'pending',
    embedding_model TEXT,
    error_message TEXT,
    metadata_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS episodic_memories (
    memory_id TEXT PRIMARY KEY,
    research_id TEXT NOT NULL,
    topic TEXT NOT NULL,
    finding TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 0.7,
    source_refs_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (research_id) REFERENCES research_runs(research_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS evaluation_runs (
    run_id TEXT PRIMARY KEY,
    engine TEXT NOT NULL,
    llm_backed INTEGER NOT NULL DEFAULT 0,
    faithfulness_score REAL,
    answer_relevance_score REAL,
    context_precision_score REAL,
    context_recall_score REAL,
    overall_score REAL,
    case_count INTEGER NOT NULL DEFAULT 0,
    results_json TEXT NOT NULL,
    summary TEXT,
    report_markdown TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runtime_settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


class AppDatabase:
    """Thin, synchronous SQLite repository with WAL mode and foreign keys."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)

    # --- Research Runs ---
    def create_research_run(
        self,
        research_id: str,
        goal: str,
        mode: str,
        llm_provider: str,
        llm_model: str,
    ) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO research_runs
                (research_id, goal, mode, status, llm_provider, llm_model, events_json, sources_json, claims_json, created_at, updated_at)
                VALUES (?, ?, ?, 'pending', ?, ?, '[]', '[]', '[]', ?, ?)
                """,
                (research_id, goal, mode, llm_provider, llm_model, now, now),
            )

    def update_research_run(self, research_id: str, **fields: Any) -> None:
        if not fields:
            return
        fields["updated_at"] = utc_now_iso()
        serialized: dict[str, Any] = {}
        for k, v in fields.items():
            if k in {"plan_json", "sources_json", "claims_json", "report_json", "events_json"} and not isinstance(v, str):
                serialized[k] = json.dumps(v, ensure_ascii=False)
            else:
                serialized[k] = v
        assignments = ", ".join(f"{k} = ?" for k in serialized)
        values = list(serialized.values()) + [research_id]
        with self.connect() as conn:
            conn.execute(
                f"UPDATE research_runs SET {assignments} WHERE research_id = ?",
                values,
            )

    def get_research_run(self, research_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM research_runs WHERE research_id = ?", (research_id,)
            ).fetchone()
        return self._decode_research_row(row) if row else None

    def list_research_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM research_runs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._decode_research_row(r) for r in rows]

    @staticmethod
    def _decode_research_row(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        for key, default in (
            ("plan_json", None),
            ("sources_json", []),
            ("claims_json", []),
            ("report_json", None),
            ("events_json", []),
        ):
            raw = d.get(key)
            if raw:
                try:
                    d[key] = json.loads(raw)
                except json.JSONDecodeError:
                    d[key] = default
            else:
                d[key] = default
        return d

    # --- Documents ---
    def upsert_document(self, doc: dict[str, Any]) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    document_id, filename, file_type, file_size_bytes, file_path,
                    chunk_count, page_count, status, embedding_status, embedding_model,
                    error_message, metadata_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(document_id) DO UPDATE SET
                    chunk_count = excluded.chunk_count,
                    page_count = excluded.page_count,
                    status = excluded.status,
                    embedding_status = excluded.embedding_status,
                    embedding_model = excluded.embedding_model,
                    error_message = excluded.error_message,
                    metadata_json = excluded.metadata_json,
                    updated_at = excluded.updated_at
                """,
                (
                    doc["document_id"],
                    doc["filename"],
                    doc["file_type"],
                    doc["file_size_bytes"],
                    doc["file_path"],
                    doc.get("chunk_count", 0),
                    doc.get("page_count", 0),
                    doc.get("status", "processing"),
                    doc.get("embedding_status", "pending"),
                    doc.get("embedding_model"),
                    doc.get("error_message"),
                    json.dumps(doc.get("metadata", {})),
                    doc.get("created_at", now),
                    now,
                ),
            )

    def get_document(self, document_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM documents WHERE document_id = ?", (document_id,)
            ).fetchone()
        return self._decode_doc_row(row) if row else None

    def list_documents(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()
        return [self._decode_doc_row(r) for r in rows]

    def delete_document(self, document_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM documents WHERE document_id = ?", (document_id,))
            return cur.rowcount > 0

    @staticmethod
    def _decode_doc_row(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        raw = d.pop("metadata_json", None)
        d["metadata"] = json.loads(raw) if raw else {}
        return d

    # --- Episodic Memories ---
    def add_episodic_memory(
        self,
        memory_id: str,
        research_id: str,
        topic: str,
        finding: str,
        confidence: float,
        source_refs: list[dict[str, Any]],
    ) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO episodic_memories
                (memory_id, research_id, topic, finding, confidence, source_refs_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    memory_id,
                    research_id,
                    topic,
                    finding,
                    confidence,
                    json.dumps(source_refs, ensure_ascii=False),
                    now,
                ),
            )

    def list_episodic_memories(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM episodic_memories ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        results = []
        for r in rows:
            d = dict(r)
            d["source_refs"] = json.loads(d.pop("source_refs_json", "[]"))
            results.append(d)
        return results

    # --- Evaluations ---
    def save_evaluation_run(self, run: dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO evaluation_runs (
                    run_id, engine, llm_backed, faithfulness_score,
                    answer_relevance_score, context_precision_score, context_recall_score,
                    overall_score, case_count, results_json, summary, report_markdown, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run["run_id"],
                    run["engine"],
                    1 if run.get("llm_backed") else 0,
                    run.get("faithfulness_score"),
                    run.get("answer_relevance_score"),
                    run.get("context_precision_score"),
                    run.get("context_recall_score"),
                    run.get("overall_score"),
                    run["case_count"],
                    json.dumps(run["results"], ensure_ascii=False),
                    run.get("summary", ""),
                    run.get("report_markdown", ""),
                    run.get("created_at", utc_now_iso()),
                ),
            )

    def list_evaluation_runs(self, limit: int = 25) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM evaluation_runs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._decode_eval_row(r) for r in rows]

    def get_evaluation_run(self, run_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM evaluation_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
        return self._decode_eval_row(row) if row else None

    @staticmethod
    def _decode_eval_row(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["llm_backed"] = bool(d.get("llm_backed"))
        d["results"] = json.loads(d.pop("results_json", "[]"))
        return d

    # --- Runtime Non-Secret Settings ---
    def save_runtime_settings(self, values: dict[str, Any]) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            for k, v in values.items():
                conn.execute(
                    """
                    INSERT INTO runtime_settings (key, value_json, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET
                        value_json = excluded.value_json,
                        updated_at = excluded.updated_at
                    """,
                    (k, json.dumps(v), now),
                )

    def load_runtime_settings(self) -> dict[str, Any]:
        with self.connect() as conn:
            rows = conn.execute("SELECT key, value_json FROM runtime_settings").fetchall()
        return {r["key"]: json.loads(r["value_json"]) for r in rows}

    # --- Overview Analytics ---
    def get_overview_stats(self) -> dict[str, Any]:
        with self.connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM research_runs").fetchone()[0]
            completed = conn.execute(
                "SELECT COUNT(*) FROM research_runs WHERE status = 'completed'"
            ).fetchone()[0]
            running = conn.execute(
                "SELECT COUNT(*) FROM research_runs WHERE status IN ('pending', 'planning', 'executing', 'verifying', 'synthesizing')"
            ).fetchone()[0]
            sources = conn.execute(
                "SELECT COALESCE(SUM(source_count), 0) FROM research_runs"
            ).fetchone()[0]
            avg_duration = conn.execute(
                "SELECT COALESCE(AVG(duration_seconds), 0.0) FROM research_runs WHERE status = 'completed' AND duration_seconds > 0"
            ).fetchone()[0]
            docs = conn.execute(
                "SELECT COUNT(*) FROM documents WHERE status = 'indexed'"
            ).fetchone()[0]
            chunks = conn.execute(
                "SELECT COALESCE(SUM(chunk_count), 0) FROM documents WHERE status = 'indexed'"
            ).fetchone()[0]
            evals = conn.execute("SELECT COUNT(*) FROM evaluation_runs").fetchone()[0]
        return {
            "total_investigations": int(total),
            "completed_investigations": int(completed),
            "active_investigations": int(running),
            "documents_indexed": int(docs),
            "chunks_indexed": int(chunks),
            "sources_retrieved": int(sources),
            "avg_duration_seconds": round(float(avg_duration), 2),
            "evaluation_runs": int(evals),
        }
