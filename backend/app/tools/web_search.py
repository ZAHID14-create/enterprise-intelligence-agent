"""Web Search Tool supporting Tavily API and DuckDuckGo fallback."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from app.schemas.research import SourceReference
from app.tools.base import BaseTool, ToolResult

logger = logging.getLogger(__name__)


class WebSearchTool(BaseTool):
    name = "web_search"
    description = (
        "Searches the live internet for current enterprise information, vendor pricing, "
        "security certifications, regulatory updates, and official documentation. "
        "Preserves real source URLs, titles, snippets, and publication dates."
    )
    argument_hint = '{"query": "<concise search string>", "max_results": 5}'

    def __init__(
        self,
        provider: str = "duckduckgo",
        tavily_api_key: str = "",
        default_max_results: int = 6,
        timeout_seconds: int = 15,
    ) -> None:
        self.provider = provider.lower()
        self.tavily_api_key = tavily_api_key.strip()
        self.default_max_results = default_max_results
        self.timeout_seconds = timeout_seconds

    async def execute(self, **kwargs: Any) -> ToolResult:
        query = str(kwargs.get("query", "")).strip()
        if not query:
            return ToolResult(
                tool_name=self.name,
                success=False,
                summary="Web search requires a non-empty query.",
                error="Missing 'query' argument.",
            )
        max_results = int(kwargs.get("max_results", self.default_max_results))
        max_results = max(1, min(max_results, 12))

        errors: list[str] = []
        if self.provider == "tavily" and self.tavily_api_key:
            try:
                results = await self._search_tavily(query, max_results)
                return self._build_result(query, results, "tavily")
            except Exception as exc:
                logger.warning("Tavily search failed, falling back to DuckDuckGo: %s", exc)
                errors.append(f"tavily: {exc}")

        try:
            results = await self._search_duckduckgo(query, max_results)
            return self._build_result(query, results, "duckduckgo")
        except Exception as exc:
            errors.append(f"duckduckgo: {exc}")
            return ToolResult(
                tool_name=self.name,
                success=False,
                summary=f"Web search failed for '{query}'.",
                error="; ".join(errors),
            )

    async def _search_tavily(self, query: str, max_results: int) -> list[dict[str, Any]]:
        payload = {
            "api_key": self.tavily_api_key,
            "query": query,
            "max_results": max_results,
            "search_depth": "advanced",
            "include_answer": False,
        }
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            resp = await client.post("https://api.tavily.com/search", json=payload)
            resp.raise_for_status()
            data = resp.json()
        items = data.get("results", [])
        return [
            {
                "title": item.get("title") or "Untitled Web Result",
                "url": item.get("url") or "",
                "snippet": (item.get("content") or "")[:900],
                "published_date": item.get("published_date"),
                "score": item.get("score"),
            }
            for item in items
            if item.get("url")
        ]

    async def _search_duckduckgo(self, query: str, max_results: int) -> list[dict[str, Any]]:
        def _run() -> list[dict[str, Any]]:
            try:
                from ddgs import DDGS  # newer package name
            except ImportError:
                from duckduckgo_search import DDGS

            with DDGS() as ddgs:
                raw = list(ddgs.text(query, max_results=max_results))
            return [
                {
                    "title": item.get("title") or "Untitled Web Result",
                    "url": item.get("href") or item.get("url") or "",
                    "snippet": (item.get("body") or item.get("snippet") or "")[:900],
                    "published_date": item.get("date"),
                    "score": None,
                }
                for item in raw
                if item.get("href") or item.get("url")
            ]

        return await asyncio.to_thread(_run)

    def _build_result(
        self, query: str, items: list[dict[str, Any]], backend: str
    ) -> ToolResult:
        sources: list[SourceReference] = []
        for idx, item in enumerate(items, start=1):
            sources.append(
                SourceReference(
                    source_id=f"web_pending_{idx}",
                    source_type="web",
                    title=item["title"],
                    url=item["url"],
                    snippet=item["snippet"],
                    published_date=item.get("published_date"),
                    relevance_score=(
                        round(float(item["score"]), 4) if item.get("score") is not None else None
                    ),
                )
            )
        if not sources:
            return ToolResult(
                tool_name=self.name,
                success=False,
                summary=f"No web results returned via {backend} for '{query}'.",
                error="Empty web search results.",
                data=[],
            )
        return ToolResult(
            tool_name=self.name,
            success=True,
            summary=f"Retrieved {len(sources)} web source(s) via {backend} for '{query}'.",
            data=items,
            sources=sources,
        )
