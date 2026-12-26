"""Tests for Working Memory, Episodic Memory persistence, and staleness detection."""

from __future__ import annotations

from app.memory.episodic_memory import EpisodicMemory
from app.memory.working_memory import WorkingMemory
from app.schemas.research import ClaimVerification, SourceReference


def test_working_memory_sliding_window():
    wm = WorkingMemory(goal="Test goal", window_size=4)
    for i in range(6):
        wm.record_observation(f"T{i}", "sql_query", f"Observation {i}", [f"Source {i}"], True)
    recent = wm.recent_observations()
    assert len(recent) == 4
    assert recent[0].task_id == "T2"
    assert "Observation 5" in wm.format_context()


def test_episodic_memory_stores_and_recalls(temp_env):
    temp_env["db"].create_research_run("res_1", "EU Fintech Security", "standard", "mock", "mock-v1")
    mem = EpisodicMemory(
        db=temp_env["db"],
        embedding_provider=temp_env["embedder"],
        vector_store=temp_env["vector_store"],
        staleness_days=90,
    )
    claims = [
        ClaimVerification(
            claim_id="C1",
            statement="Adyen supports PCI DSS Level 1 and ISO 27001 in Europe.",
            verification_status="verified",
            confidence=0.9,
            source_ids=["Source 1"],
        ),
        ClaimVerification(
            claim_id="C2",
            statement="Unverified rumor about pricing.",
            verification_status="unsupported",
            confidence=0.2,
            source_ids=[],
        ),
    ]
    sources = {
        "Source 1": SourceReference(
            source_id="Source 1",
            source_type="sql",
            title="Cert Table",
            sql_query="SELECT * FROM security_certifications",
            snippet="Adyen PCI DSS Level 1",
        )
    }
    saved = mem.store_findings("res_1", "EU Fintech Security", claims, sources)
    assert saved == 1

    recalled = mem.recall("Adyen PCI DSS Level 1 security", top_k=3, min_relevance=0.05)
    assert len(recalled) >= 1
    assert "Adyen" in recalled[0]["finding"]
    assert recalled[0]["is_stale"] is False
