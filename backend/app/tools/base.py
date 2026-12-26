"""Abstract tool interface, structured ToolResult, and bounded retry runner."""

from __future__ import annotations

import asyncio
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from app.schemas.research import SourceReference

logger = logging.getLogger(__name__)


@dataclass
class ToolResult:
    tool_name: str
    success: bool
    summary: str
    data: Any = None
    sources: list[SourceReference] = field(default_factory=list)
    error: str | None = None
    attempts: int = 1
    latency_ms: int = 0


class BaseTool(ABC):
    """Independent, stateless agent tool with explicit schema metadata."""

    name: str
    description: str
    argument_hint: str

    @abstractmethod
    async def execute(self, **kwargs: Any) -> ToolResult:
        raise NotImplementedError


async def run_tool_with_retry(
    tool: BaseTool,
    kwargs: dict[str, Any],
    max_retries: int = 2,
    timeout_seconds: int = 20,
) -> ToolResult:
    """Execute a tool with bounded retries, exponential backoff, and hard timeout."""
    attempts = 0
    last_error = ""
    start = time.monotonic()

    while attempts <= max_retries:
        attempts += 1
        try:
            result = await asyncio.wait_for(
                tool.execute(**kwargs),
                timeout=timeout_seconds,
            )
            result.attempts = attempts
            result.latency_ms = int((time.monotonic() - start) * 1000)
            if result.success:
                return result
            last_error = result.error or "Tool returned unsuccessful status."
        except asyncio.TimeoutError:
            last_error = f"Tool '{tool.name}' timed out after {timeout_seconds}s."
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"

        logger.warning(
            "Tool %s attempt %d/%d failed: %s",
            tool.name,
            attempts,
            max_retries + 1,
            last_error,
        )
        if attempts <= max_retries:
            await asyncio.sleep(min(2.0, 0.4 * (2 ** (attempts - 1))))

    return ToolResult(
        tool_name=tool.name,
        success=False,
        summary=f"Tool '{tool.name}' failed after {attempts} attempt(s): {last_error}",
        error=last_error,
        attempts=attempts,
        latency_ms=int((time.monotonic() - start) * 1000),
    )
