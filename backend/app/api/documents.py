"""Document ingestion, knowledge base listing/deletion, and semantic search endpoints."""

from __future__ import annotations

import asyncio
import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from app.guardrails.file_guard import FileValidationError, validate_upload
from app.schemas.documents import (
    DocumentInfo,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Knowledge Base"])


@router.post("/documents/upload", response_model=DocumentInfo)
async def upload_document(request: Request, file: UploadFile = File(...)) -> DocumentInfo:
    settings = request.app.state.settings
    db = request.app.state.db
    rag = request.app.state.rag_pipeline

    raw_bytes = await file.read()
    try:
        safe_name, file_type = validate_upload(
            filename=file.filename or "",
            content=raw_bytes,
            content_type=file.content_type,
            max_upload_mb=settings.max_upload_mb,
        )
    except FileValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    doc_id = f"doc_{uuid.uuid4().hex[:12]}"
    upload_dir = Path(settings.upload_dir).resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)
    saved_path = upload_dir / f"{doc_id}_{safe_name}"
    saved_path.write_bytes(raw_bytes)

    doc_record = {
        "document_id": doc_id,
        "filename": safe_name,
        "file_type": file_type,
        "file_size_bytes": len(raw_bytes),
        "file_path": str(saved_path),
        "chunk_count": 0,
        "page_count": 0,
        "status": "processing",
        "embedding_status": "processing",
        "embedding_model": settings.embedding_model,
        "metadata": {},
    }
    db.upsert_document(doc_record)

    try:
        chunks, doc_meta = await asyncio.to_thread(
            rag.ingest_file,
            document_id=doc_id,
            filename=safe_name,
            file_path=saved_path,
            file_type=file_type,
            extra_metadata={"source_upload": True},
        )
        doc_record.update(
            {
                "chunk_count": len(chunks),
                "page_count": int(doc_meta.get("page_count", 1)),
                "status": "indexed",
                "embedding_status": "completed",
                "embedding_model": rag.embedding_provider.model_name,
                "metadata": doc_meta,
            }
        )
        db.upsert_document(doc_record)
    except Exception as exc:
        logger.exception("Document ingestion failed for %s: %s", safe_name, exc)
        doc_record.update(
            {
                "status": "failed",
                "embedding_status": "failed",
                "error_message": str(exc)[:500],
            }
        )
        db.upsert_document(doc_record)
        raise HTTPException(
            status_code=500, detail=f"Failed to process document: {exc}"
        ) from exc

    stored = db.get_document(doc_id)
    assert stored is not None
    return DocumentInfo.model_validate(stored)


@router.get("/documents")
async def list_documents(request: Request) -> dict:
    db = request.app.state.db
    docs = db.list_documents()
    return {
        "total": len(docs),
        "items": [DocumentInfo.model_validate(d).model_dump() for d in docs],
    }


@router.delete("/documents/{document_id}")
async def delete_document(document_id: str, request: Request) -> dict:
    db = request.app.state.db
    rag = request.app.state.rag_pipeline
    doc = db.get_document(document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    try:
        rag.delete_document(document_id)
    except Exception as exc:
        logger.warning("Failed to delete vectors for %s: %s", document_id, exc)

    file_path = Path(doc.get("file_path", ""))
    if file_path.exists():
        try:
            file_path.unlink()
        except OSError:
            pass

    db.delete_document(document_id)
    return {"deleted": True, "document_id": document_id}


@router.post("/knowledge/search", response_model=KnowledgeSearchResponse)
async def search_knowledge(
    body: KnowledgeSearchRequest, request: Request
) -> KnowledgeSearchResponse:
    rag = request.app.state.rag_pipeline
    try:
        hits = await asyncio.to_thread(
            rag.search,
            query=body.query,
            top_k=body.top_k,
            min_relevance=body.min_relevance,
            document_ids=body.document_ids,
            file_type=body.file_type,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Semantic search failed: {exc}") from exc

    return KnowledgeSearchResponse(
        query=body.query,
        total_hits=len(hits),
        embedding_model=rag.embedding_provider.model_name,
        results=hits,
    )
