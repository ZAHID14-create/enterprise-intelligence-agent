"""Research lifecycle, SSE streaming, cancellation, history, and PDF export endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse

from app.llm.base import LLMNotConfiguredError
from app.schemas.research import (
    IntelligenceDossier,
    ResearchDetailResponse,
    ResearchStartRequest,
    ResearchStartResponse,
    ResearchStatus,
)
from app.services.pdf_export import generate_dossier_pdf

router = APIRouter(prefix="/api/research", tags=["Research"])


@router.post("/start", response_model=ResearchStartResponse)
async def start_research(body: ResearchStartRequest, request: Request) -> ResearchStartResponse:
    manager = request.app.state.research_manager
    try:
        research_id = manager.start_research(
            goal=body.goal,
            mode=body.mode,
            max_iterations=body.max_iterations,
            use_episodic_memory=body.use_episodic_memory,
            document_ids=body.document_ids,
        )
    except LLMNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return ResearchStartResponse(
        research_id=research_id,
        status=ResearchStatus.pending,
        message="Autonomous research investigation initiated.",
    )


@router.get("/history")
async def research_history(request: Request, limit: int = 50) -> dict:
    db = request.app.state.db
    safe_limit = max(1, min(limit, 200))
    runs = db.list_research_runs(limit=safe_limit)
    items = [
        {
            "research_id": r["research_id"],
            "goal": r["goal"],
            "title": (r.get("report_json") or {}).get("title")
            or (r.get("plan_json") or {}).get("title")
            or r["goal"][:100],
            "mode": r["mode"],
            "status": r["status"],
            "llm_provider": r.get("llm_provider"),
            "llm_model": r.get("llm_model"),
            "iteration_count": r.get("iteration_count", 0),
            "source_count": r.get("source_count", 0),
            "duration_seconds": r.get("duration_seconds", 0.0),
            "created_at": r["created_at"],
            "completed_at": r.get("completed_at"),
            "has_report": bool(r.get("report_json")),
        }
        for r in runs
    ]
    return {"total": len(items), "items": items}


@router.get("/{research_id}", response_model=ResearchDetailResponse)
async def get_research(research_id: str, request: Request) -> ResearchDetailResponse:
    db = request.app.state.db
    row = db.get_research_run(research_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Research investigation not found.")
    return ResearchDetailResponse(
        research_id=row["research_id"],
        goal=row["goal"],
        mode=row["mode"],
        status=ResearchStatus(row["status"]),
        llm_provider=row.get("llm_provider"),
        llm_model=row.get("llm_model"),
        plan=row.get("plan_json"),
        sources=row.get("sources_json") or [],
        claims=row.get("claims_json") or [],
        report=row.get("report_json"),
        events=row.get("events_json") or [],
        error_message=row.get("error_message"),
        iteration_count=row.get("iteration_count", 0),
        source_count=row.get("source_count", 0),
        duration_seconds=row.get("duration_seconds", 0.0),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        completed_at=row.get("completed_at"),
    )


@router.get("/{research_id}/stream")
async def stream_research(research_id: str, request: Request) -> StreamingResponse:
    manager = request.app.state.research_manager
    return StreamingResponse(
        manager.stream_events(research_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{research_id}/cancel")
async def cancel_research(research_id: str, request: Request) -> dict:
    db = request.app.state.db
    if db.get_research_run(research_id) is None:
        raise HTTPException(status_code=404, detail="Research investigation not found.")
    cancelled = request.app.state.research_manager.cancel_research(research_id)
    return {
        "research_id": research_id,
        "cancellation_requested": cancelled,
        "message": "Cancellation signal sent." if cancelled else "Research run is already finished.",
    }


@router.get("/{research_id}/export/pdf")
async def export_research_pdf(research_id: str, request: Request) -> Response:
    db = request.app.state.db
    row = db.get_research_run(research_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Research investigation not found.")
    report_dict = row.get("report_json")
    if not report_dict:
        raise HTTPException(status_code=400, detail="Report is not ready for PDF export yet.")
    dossier = IntelligenceDossier.model_validate(report_dict)
    pdf_bytes = generate_dossier_pdf(dossier)
    safe_name = f"EIA_Dossier_{research_id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )
