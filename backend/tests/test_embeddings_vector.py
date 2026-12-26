"""Tests for RAG embeddings, ChromaDB vector persistence, filtering, and deletion."""

from __future__ import annotations

from pathlib import Path

from app.rag.pipeline import RAGPipeline


def test_rag_ingest_search_filter_and_delete(temp_env):
    tmp_path: Path = temp_env["tmp_path"]
    rag = RAGPipeline(
        embedding_provider=temp_env["embedder"],
        vector_store=temp_env["vector_store"],
        chunk_size=400,
        chunk_overlap=60,
    )

    doc1 = tmp_path / "adyen.md"
    doc1.write_text("# Adyen Review\nAdyen holds PCI DSS Level 1 and ISO 27001 certifications.", encoding="utf-8")
    doc2 = tmp_path / "tink.html"
    doc2.write_text("<html><body><main>Tink provides open banking PSD2 account aggregation APIs.</main></body></html>", encoding="utf-8")

    chunks1, _ = rag.ingest_file("doc_1", "adyen.md", doc1, "markdown")
    chunks2, _ = rag.ingest_file("doc_2", "tink.html", doc2, "html")
    assert len(chunks1) >= 1 and len(chunks2) >= 1

    hits = rag.search("PCI DSS ISO 27001", top_k=3, min_relevance=0.05)
    assert hits
    assert hits[0].document_name == "adyen.md"
    assert hits[0].chunk_id.startswith("doc_1_")

    # Metadata filter by file_type
    html_hits = rag.search("open banking PSD2", top_k=5, min_relevance=0.0, file_type="html")
    assert all(h.document_id == "doc_2" for h in html_hits)

    context = rag.build_context(hits)
    assert "adyen.md" in context and "Chunk:" in context

    rag.delete_document("doc_1")
    after_delete = rag.search("PCI DSS", top_k=5, min_relevance=0.0, document_ids=["doc_1"])
    assert after_delete == []
