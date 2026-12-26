"""Non-secret runtime settings endpoints (never exposes API keys)."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.schemas.evaluation import PublicSettingsResponse, SettingsUpdateRequest

router = APIRouter(prefix="/api/settings", tags=["Settings"])


def _to_public(settings) -> PublicSettingsResponse:
    return PublicSettingsResponse(
        app_name=settings.app_name,
        app_env=settings.app_env,
        llm_provider=settings.llm_provider,
        llm_configured=settings.llm_configured,
        gemini_key_present=bool(settings.gemini_api_key.strip()),
        openai_key_present=bool(settings.openai_api_key.strip()),
        gemini_model=settings.gemini_model,
        openai_model=settings.openai_model,
        active_llm_model=settings.active_llm_model,
        search_provider=settings.search_provider,
        tavily_key_present=settings.tavily_configured,
        vector_store_provider=settings.vector_store_provider,
        embedding_model=settings.embedding_model,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        rag_top_k=settings.rag_top_k,
        rag_min_relevance=settings.rag_min_relevance,
        max_agent_iterations=settings.max_agent_iterations,
        max_execution_seconds=settings.max_execution_seconds,
        max_tool_retries=settings.max_tool_retries,
        sql_max_rows=settings.sql_max_rows,
        max_upload_mb=settings.max_upload_mb,
    )


@router.get("", response_model=PublicSettingsResponse)
async def get_settings_endpoint(request: Request) -> PublicSettingsResponse:
    return _to_public(request.app.state.settings)


@router.put("", response_model=PublicSettingsResponse)
async def update_settings_endpoint(
    body: SettingsUpdateRequest, request: Request
) -> PublicSettingsResponse:
    settings = request.app.state.settings
    db = request.app.state.db

    updates = body.model_dump(exclude_none=True)
    for key, val in updates.items():
        if hasattr(settings, key):
            setattr(settings, key, val)

    # Keep web search tool provider synchronized when updated
    if "search_provider" in updates:
        web_tool = request.app.state.tool_registry.get("web_search")
        if web_tool is not None:
            web_tool.provider = updates["search_provider"]

    if updates:
        db.save_runtime_settings(updates)
    return _to_public(settings)
