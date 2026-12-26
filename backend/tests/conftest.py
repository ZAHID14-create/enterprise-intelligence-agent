"""Shared pytest fixtures including deterministic offline embedding/vector/LLM fakes for unit & integration tests."""

from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path
from typing import Any, Sequence

import pytest

from app.core.config import Settings
from app.core.database import AppDatabase
from app.core.sample_data import seed_enterprise_database
from app.llm.base import LLMClient
from app.rag.embeddings import EmbeddingProvider
from app.rag.vector_store import create_vector_store


class DeterministicTestEmbeddingProvider(EmbeddingProvider):
    """Fast, deterministic bag-of-words hashed vector embedder strictly for offline pytest tests."""

    dim = 64

    @property
    def model_name(self) -> str:
        return "test-deterministic-hash-64"

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        if not tokens:
            return vec
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = digest[0] % self.dim
            sign = 1.0 if (digest[1] % 2 == 0) else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        return self._embed(query)


class ScriptedMockLLM(LLMClient):
    """Mock LLM returning structured JSON matching Planner/ReAct/Verifier/Synthesizer calls."""

    provider_name = "mock"
    model_name = "mock-llm-v1"

    def __init__(self, responses: list[str] | None = None) -> None:
        self.responses = list(responses or [])
        self.calls: list[dict[str, Any]] = []

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 2500,
    ) -> str:
        self.calls.append({"system": system_prompt[:80], "user": user_prompt[:160]})
        if self.responses:
            return self.responses.pop(0)

        import json

        if "Lead Research Planner" in system_prompt:
            return json.dumps(
                {
                    "title": "European Fintech API Comparison",
                    "objective_summary": "Compare Adyen, Tink, and TrueLayer across pricing, security, and compliance.",
                    "information_requirements": ["Pricing models", "Security certifications", "PSD2/DORA status"],
                    "methodology_notes": "Multi-tool enterprise investigation.",
                    "tasks": [
                        {
                            "task_id": "T1",
                            "title": "Inspect internal SQL vendor records",
                            "description": "Retrieve pricing tiers and certifications from internal SQLite.",
                            "priority": "high",
                            "depends_on": [],
                            "recommended_tools": ["sql_query"],
                            "search_query": "Adyen Tink TrueLayer pricing certifications",
                            "completion_criteria": "Vendor SQL rows collected",
                        },
                        {
                            "task_id": "T2",
                            "title": "Check internal documents and web",
                            "description": "Retrieve security notes from internal documents.",
                            "priority": "medium",
                            "depends_on": ["T1"],
                            "recommended_tools": ["vector_search"],
                            "search_query": "European fintech security compliance DORA",
                            "completion_criteria": "Document excerpts retrieved",
                        },
                    ],
                }
            )
        if "ReAct Execution Controller" in system_prompt:
            if "sql_query" in user_prompt and "T1 -" in user_prompt:
                if "No prior observations" in user_prompt:
                    return json.dumps(
                        {
                            "action": "sql_query",
                            "arguments": {"sql": "SELECT vendor_name, headquarters, category FROM fintech_vendors LIMIT 10"},
                            "brief_rationale": "Retrieve internal fintech vendor roster.",
                            "missing_information": "",
                        }
                    )
                return json.dumps(
                    {
                        "action": "complete_task",
                        "arguments": {},
                        "brief_rationale": "Sufficient SQL evidence collected.",
                        "missing_information": "",
                    }
                )
            if "No prior observations" in user_prompt:
                return json.dumps(
                    {
                        "action": "vector_search",
                        "arguments": {"query": "security certifications DORA", "top_k": 3},
                        "brief_rationale": "Check internal compliance documentation.",
                        "missing_information": "",
                    }
                )
            return json.dumps(
                {
                    "action": "complete_task",
                    "arguments": {},
                    "brief_rationale": "Document search completed.",
                    "missing_information": "",
                }
            )
        if "Fact Verification & Citation Auditor" in system_prompt:
            return json.dumps(
                {
                    "claims": [
                        {
                            "claim_id": "C1",
                            "statement": "Adyen is headquartered in Amsterdam, Netherlands.",
                            "verification_status": "verified",
                            "confidence": 0.92,
                            "source_ids": ["Source 1"],
                            "notes": "Confirmed by internal SQLite vendor table.",
                        },
                        {
                            "claim_id": "C2",
                            "statement": "Hallucinated claim referencing non-existent source.",
                            "verification_status": "verified",
                            "confidence": 0.95,
                            "source_ids": ["Source 999"],
                            "notes": "Should be downgraded by verifier guardrail.",
                        },
                    ],
                    "conflicts": [],
                    "missing_gaps": ["Live 2026 public pricing requires web verification."],
                }
            )
        return json.dumps(
            {
                "title": "European Fintech API Intelligence Dossier",
                "executive_summary": "Adyen operates from Amsterdam [Source 1]. Fabricated citation removed [Source 999].",
                "research_objective": "Compare top European fintech API providers.",
                "investigation_methodology": "Plan-and-Solve with SQL and Vector tools.",
                "key_findings": ["Adyen is headquartered in Amsterdam [Source 1]."],
                "detailed_analysis": "Detailed review grounded in internal records [Source 1].",
                "comparative_tables": [
                    {
                        "title": "Vendor Overview",
                        "columns": ["Vendor", "Headquarters"],
                        "rows": [{"entity": "Adyen", "attributes": {"Headquarters": "Amsterdam, Netherlands"}}],
                    }
                ],
                "pricing_analysis": "See internal SQLite vendor_pricing_tiers [Source 1].",
                "security_compliance_analysis": "ISO 27001 and SOC 2 tracked internally.",
                "risks_and_limitations": ["External web pricing was mocked in test mode."],
                "conflicting_information": [],
                "verified_conclusions": ["Adyen headquarters verified via SQL [Source 1]."],
                "unverified_or_missing": ["Current external list pricing."],
            }
        )


@pytest.fixture
def temp_env(tmp_path: Path):
    app_db_path = tmp_path / "app_state.db"
    ent_db_path = tmp_path / "enterprise_data.db"
    chroma_dir = tmp_path / "chroma"
    vec_db_path = tmp_path / "vectors.db"
    uploads_dir = tmp_path / "uploads"
    reports_dir = tmp_path / "reports"
    eval_dir = tmp_path / "evals"
    seed_enterprise_database(str(ent_db_path))

    settings = Settings(
        app_env="test",
        app_db_path=str(app_db_path),
        enterprise_db_path=str(ent_db_path),
        chroma_persist_dir=str(chroma_dir),
        vector_db_path=str(vec_db_path),
        upload_dir=str(uploads_dir),
        reports_dir=str(reports_dir),
        eval_dir=str(eval_dir),
        gemini_api_key="",
        openai_api_key="",
        tavily_api_key="",
    )
    settings.ensure_directories()
    db = AppDatabase(str(app_db_path))
    embedder = DeterministicTestEmbeddingProvider()
    vector_store = create_vector_store(
        provider="sqlite",
        chroma_persist_dir=str(chroma_dir),
        sqlite_db_path=str(vec_db_path),
    )
    settings.vector_store_provider = vector_store.provider_name  # type: ignore[assignment]
    return {
        "tmp_path": tmp_path,
        "settings": settings,
        "db": db,
        "embedder": embedder,
        "vector_store": vector_store,
    }
