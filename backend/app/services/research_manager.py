"""Asynchronous Research Manager handling background agent runs, cancellation, and SSE pub/sub."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator, Optional

from app.agent.orchestrator import AgentOrchestrator
from app.core.config import Settings
from app.core.database import AppDatabase, utc_now_iso
from app.llm.factory import create_llm_client
from app.memory.episodic_memory import EpisodicMemory
from app.schemas.research import ResearchMode, ResearchStatus
from app.tools.registry import ToolRegistry
from app.tools.sql_tool import ReadOnlySQLTool

logger = logging.getLogger(__name__)


@dataclass
class ActiveRun:
    research_id: str
    cancel_event: asyncio.Event = field(default_factory=asyncio.Event)
    subscribers: list[asyncio.Queue[dict[str, Any]]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    task: Optional[asyncio.Task[None]] = None
    finished: bool = False


class ResearchManager:
    """Tracks live research investigations, supports cancellation, and streams SSE events."""

    def __init__(
        self,
        db: AppDatabase,
        settings: Settings,
        tool_registry: ToolRegistry,
        episodic_memory: EpisodicMemory,
        sql_tool: ReadOnlySQLTool,
    ) -> None:
        self.db = db
        self.settings = settings
        self.tool_registry = tool_registry
        self.episodic_memory = episodic_memory
        self.sql_tool = sql_tool
        self._active: dict[str, ActiveRun] = {}

    def start_research(
        self,
        goal: str,
        mode: ResearchMode | str,
        max_iterations: Optional[int] = None,
        use_episodic_memory: bool = True,
        document_ids: Optional[list[str]] = None,
        llm_override=None,
    ) -> str:
        """Create a persisted research record and launch the autonomous agent asynchronously."""
        mode_enum = mode if isinstance(mode, ResearchMode) else ResearchMode(mode)
        llm = llm_override if llm_override is not None else create_llm_client(self.settings)

        research_id = f"res_{uuid.uuid4().hex[:12]}"
        self.db.create_research_run(
            research_id=research_id,
            goal=goal,
            mode=mode_enum.value,
            llm_provider=llm.provider_name,
            llm_model=llm.model_name,
        )

        active = ActiveRun(research_id=research_id)
        self._active[research_id] = active

        orchestrator = AgentOrchestrator(
            db=self.db,
            llm=llm,
            tool_registry=self.tool_registry,
            episodic_memory=self.episodic_memory,
            sql_tool=self.sql_tool,
            max_iterations=self.settings.max_agent_iterations,
            max_execution_seconds=self.settings.max_execution_seconds,
            max_tool_retries=self.settings.max_tool_retries,
            tool_timeout_seconds=self.settings.tool_timeout_seconds,
            working_memory_window=self.settings.working_memory_window,
        )

        async def _emit(event_type: str, data: dict[str, Any]) -> None:
            payload = {
                "event": event_type,
                "research_id": research_id,
                "timestamp": utc_now_iso(),
                "data": data,
            }
            active.events.append(payload)
            # Persist concise event log incrementally for reconnects & history
            self.db.update_research_run(research_id, events_json=active.events)
            for q in list(active.subscribers):
                try:
                    q.put_nowait(payload)
                except asyncio.QueueFull:
                    pass

        async def _runner() -> None:
            try:
                await orchestrator.run(
                    research_id=research_id,
                    goal=goal,
                    mode=mode_enum,
                    emit=_emit,
                    cancel_event=active.cancel_event,
                    max_iterations_override=max_iterations,
                    use_episodic_memory=use_episodic_memory,
                    document_ids=document_ids,
                )
            finally:
                active.finished = True
                sentinel = {"event": "__close__", "research_id": research_id, "data": {}}
                for q in list(active.subscribers):
                    try:
                        q.put_nowait(sentinel)
                    except asyncio.QueueFull:
                        pass

        active.task = asyncio.create_task(_runner(), name=f"eia-{research_id}")
        return research_id

    def cancel_research(self, research_id: str) -> bool:
        """Signal cooperative cancellation for an active research run."""
        active = self._active.get(research_id)
        if active is None or active.finished:
            row = self.db.get_research_run(research_id)
            if row and row["status"] in {"pending", "planning", "executing", "verifying", "synthesizing"}:
                self.db.update_research_run(
                    research_id,
                    status=ResearchStatus.cancelled.value,
                    completed_at=utc_now_iso(),
                )
                return True
            return False
        active.cancel_event.set()
        return True

    async def stream_events(self, research_id: str) -> AsyncGenerator[str, None]:
        """Yield properly formatted SSE frames with replay of previously emitted events."""
        active = self._active.get(research_id)
        if active is None:
            row = self.db.get_research_run(research_id)
            if row is None:
                yield _format_sse("error", {"error": "Research run not found."})
                return
            for evt in row.get("events_json") or []:
                yield _format_sse(evt.get("event", "message"), evt)
            yield _format_sse(
                "stream_end", {"status": row.get("status"), "research_id": research_id}
            )
            return

        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        # Subscribe first, then replay current events
        active.subscribers.append(queue)
        replayed = len(active.events)
        try:
            for evt in list(active.events[:replayed]):
                yield _format_sse(evt["event"], evt)
            if active.finished:
                yield _format_sse("stream_end", {"research_id": research_id})
                return

            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    # Keep-alive comment prevents proxy/browser SSE disconnects
                    yield ": keep-alive\n\n"
                    if active.finished:
                        break
                    continue
                if item.get("event") == "__close__":
                    yield _format_sse("stream_end", {"research_id": research_id})
                    break
                yield _format_sse(item["event"], item)
        finally:
            if queue in active.subscribers:
                active.subscribers.remove(queue)

    async def shutdown(self) -> None:
        for active in list(self._active.values()):
            if not active.finished and active.task:
                active.cancel_event.set()
                active.task.cancel()


def _format_sse(event_name: str, payload: dict[str, Any]) -> str:
    return f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
