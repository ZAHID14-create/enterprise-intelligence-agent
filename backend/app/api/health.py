"""Health, overview analytics, and SQL schema inspection endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter(prefix="/api", tags=["System"])


@router.get("/health")
async def health_check(request: Request) -> dict:
    settings = request.app.state.settings
    db = request.app.state.db
    stats = db.get_overview_stats()
    return {
        "status": "healthy",
        "service": settings.app_name,
        "environment": settings.app_env,
        "llm_provider": settings.llm_provider,
        "llm_model": settings.active_llm_model,
        "llm_configured": settings.llm_configured,
        "search_provider": settings.search_provider,
        "tavily_configured": settings.tavily_configured,
        "vector_store_provider": settings.vector_store_provider,
        "embedding_model": settings.embedding_model,
        "stats": stats,
    }


@router.get("/overview")
async def overview(request: Request) -> dict:
    db = request.app.state.db
    stats = db.get_overview_stats()
    recent_runs = db.list_research_runs(limit=10)
    recent_activity = [
        {
            "research_id": r["research_id"],
            "goal": r["goal"],
            "title": (r.get("report_json") or {}).get("title")
            or (r.get("plan_json") or {}).get("title")
            or r["goal"][:80],
            "status": r["status"],
            "mode": r["mode"],
            "source_count": r.get("source_count", 0),
            "duration_seconds": r.get("duration_seconds", 0.0),
            "created_at": r["created_at"],
        }
        for r in recent_runs
    ]
    latest_evals = db.list_evaluation_runs(limit=1)
    return {
        "stats": stats,
        "recent_activity": recent_activity,
        "latest_evaluation": (
            {
                "run_id": latest_evals[0]["run_id"],
                "engine": latest_evals[0]["engine"],
                "llm_backed": latest_evals[0]["llm_backed"],
                "faithfulness_score": latest_evals[0]["faithfulness_score"],
                "answer_relevance_score": latest_evals[0]["answer_relevance_score"],
                "overall_score": latest_evals[0]["overall_score"],
            }
            if latest_evals
            else None
        ),
        "agent_status": {
            "active_investigations": stats["active_investigations"],
            "state": "running" if stats["active_investigations"] > 0 else "ready",
        },
    }


@router.get("/database/schema")
async def sql_schema(request: Request) -> dict:
    sql_tool = request.app.state.sql_tool
    return {"tables": sql_tool.get_schema_summary()}
