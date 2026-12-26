"""Agent Orchestrator coordinating Memory -> Plan -> ReAct Execute -> Verify -> Synthesize -> Persist."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Awaitable, Callable, Optional

from app.agent.executor import ReActExecutor
from app.agent.planner import ResearchPlanner
from app.agent.synthesizer import DossierSynthesizer
from app.agent.verifier import FactVerifier
from app.core.database import AppDatabase, utc_now_iso
from app.guardrails.injection import validate_research_goal
from app.llm.base import LLMClient
from app.memory.episodic_memory import EpisodicMemory
from app.memory.working_memory import WorkingMemory
from app.schemas.research import ResearchMode, ResearchStatus, SourceReference
from app.tools.registry import ToolRegistry
from app.tools.sql_tool import ReadOnlySQLTool

logger = logging.getLogger(__name__)

EventCallback = Callable[[str, dict[str, Any]], Awaitable[None]]


class AgentOrchestrator:
    """Runs a complete autonomous enterprise research workflow with SSE reporting."""

    def __init__(
        self,
        db: AppDatabase,
        llm: LLMClient,
        tool_registry: ToolRegistry,
        episodic_memory: EpisodicMemory,
        sql_tool: ReadOnlySQLTool,
        max_iterations: int = 12,
        max_execution_seconds: int = 300,
        max_tool_retries: int = 2,
        tool_timeout_seconds: int = 20,
        working_memory_window: int = 12,
    ) -> None:
        self.db = db
        self.llm = llm
        self.tool_registry = tool_registry
        self.episodic_memory = episodic_memory
        self.sql_tool = sql_tool
        self.max_iterations = max_iterations
        self.max_execution_seconds = max_execution_seconds
        self.max_tool_retries = max_tool_retries
        self.tool_timeout_seconds = tool_timeout_seconds
        self.working_memory_window = working_memory_window

    async def run(
        self,
        research_id: str,
        goal: str,
        mode: ResearchMode,
        emit: EventCallback,
        cancel_event: asyncio.Event,
        max_iterations_override: Optional[int] = None,
        use_episodic_memory: bool = True,
        document_ids: Optional[list[str]] = None,
    ) -> None:
        start = time.monotonic()
        effective_max_iter = max_iterations_override or self.max_iterations
        if mode == ResearchMode.quick:
            effective_max_iter = min(effective_max_iter, 6)
        elif mode == ResearchMode.deep:
            effective_max_iter = min(max(effective_max_iter, 14), 30)

        try:
            # 1. Validate goal with prompt-injection guardrails
            sanitized_goal, guardrail_warnings = validate_research_goal(goal)
            self.db.update_research_run(research_id, status=ResearchStatus.planning.value)

            # 2. Working memory + Episodic memory recall
            working_memory = WorkingMemory(
                goal=sanitized_goal, window_size=self.working_memory_window
            )
            episodic_hints: list[dict[str, Any]] = []
            if use_episodic_memory:
                episodic_hints = await asyncio.to_thread(
                    self.episodic_memory.recall, sanitized_goal, 4, 0.35
                )

            try:
                sql_schema = await asyncio.to_thread(self.sql_tool.get_schema_summary)
            except Exception as exc:
                logger.warning("Failed to read SQL schema summary: %s", exc)
                sql_schema = {}

            docs = self.db.list_documents()
            indexed_doc_names = [d["filename"] for d in docs if d["status"] == "indexed"]

            # 3. Task decomposition (Plan-and-Solve)
            planner = ResearchPlanner(self.llm)
            plan = await planner.create_plan(
                goal=sanitized_goal,
                mode=mode,
                sql_schema=sql_schema,
                indexed_doc_names=indexed_doc_names,
                episodic_hints=episodic_hints,
            )
            self.db.update_research_run(
                research_id,
                plan_json=plan.model_dump(mode="json"),
                status=ResearchStatus.executing.value,
            )
            await emit(
                "plan_created",
                {
                    "title": plan.title,
                    "task_count": len(plan.tasks),
                    "plan": plan.model_dump(mode="json"),
                    "guardrail_warnings": guardrail_warnings,
                    "episodic_hints_recalled": len(episodic_hints),
                },
            )

            if cancel_event.is_set():
                await self._mark_cancelled(research_id, emit, start)
                return

            # 4. Autonomous ReAct Execution
            executor = ReActExecutor(
                llm=self.llm,
                tool_registry=self.tool_registry,
                sql_schema=sql_schema,
                max_iterations=effective_max_iter,
                max_execution_seconds=self.max_execution_seconds,
                max_tool_retries=self.max_tool_retries,
                tool_timeout_seconds=self.tool_timeout_seconds,
            )
            sources, iterations, termination_reason = await executor.execute_plan(
                plan=plan,
                goal=sanitized_goal,
                memory=working_memory,
                emit=emit,
                cancel_event=cancel_event,
                document_ids=document_ids,
            )

            # Append recalled episodic findings as explicitly tagged historical sources
            if episodic_hints and len(sources) < 40:
                for hint in episodic_hints[:3]:
                    src_id = f"Source {len(sources) + 1}"
                    sources.append(
                        SourceReference(
                            source_id=src_id,
                            source_type="episodic_memory",
                            title=f"Prior Finding: {hint.get('topic', 'Investigation')}",
                            snippet=str(hint.get("finding", "")),
                            published_date=str(hint.get("created_at", ""))[:10] or None,
                            relevance_score=hint.get("relevance_score"),
                            is_stale=bool(hint.get("is_stale")),
                        )
                    )

            self.db.update_research_run(
                research_id,
                plan_json=plan.model_dump(mode="json"),
                sources_json=[s.model_dump(mode="json") for s in sources],
                iteration_count=iterations,
                source_count=len(sources),
            )

            if cancel_event.is_set() or termination_reason == "cancelled":
                await self._mark_cancelled(research_id, emit, start)
                return

            # 5. Fact Verification & Citation Audit
            self.db.update_research_run(research_id, status=ResearchStatus.verifying.value)
            verifier = FactVerifier(self.llm)
            claims, conflicts, missing_gaps = await verifier.verify_sources(
                goal=sanitized_goal, sources=sources
            )
            self.db.update_research_run(
                research_id,
                claims_json=[c.model_dump(mode="json") for c in claims],
            )
            verified_count = sum(1 for c in claims if c.verification_status == "verified")
            await emit(
                "verification_completed",
                {
                    "total_claims": len(claims),
                    "verified_claims": verified_count,
                    "conflicts_found": len(conflicts),
                    "gaps_found": len(missing_gaps),
                },
            )

            # 6. Final Intelligence Dossier Synthesis
            self.db.update_research_run(research_id, status=ResearchStatus.synthesizing.value)
            duration = round(time.monotonic() - start, 2)
            exec_meta = {
                "research_id": research_id,
                "mode": mode.value,
                "llm_provider": self.llm.provider_name,
                "llm_model": self.llm.model_name,
                "iterations_executed": iterations,
                "max_iterations": effective_max_iter,
                "termination_reason": termination_reason,
                "sources_collected": len(sources),
                "claims_verified": verified_count,
                "tool_errors_recovered": len(working_memory.tool_errors),
                "episodic_hints_used": len(episodic_hints),
                "duration_seconds": duration,
                "completed_at": utc_now_iso(),
            }
            if guardrail_warnings:
                exec_meta["guardrail_warnings"] = guardrail_warnings

            synthesizer = DossierSynthesizer(self.llm)
            dossier = await synthesizer.synthesize(
                goal=sanitized_goal,
                plan=plan,
                sources=sources,
                claims=claims,
                conflicts=conflicts,
                missing_gaps=missing_gaps,
                execution_metadata=exec_meta,
            )

            await emit(
                "report_generated",
                {"title": dossier.title, "section_count": 14, "source_count": len(sources)},
            )

            # 7. Persist high-confidence findings into episodic memory
            sources_by_id = {s.source_id: s for s in sources}
            stored_memories = await asyncio.to_thread(
                self.episodic_memory.store_findings,
                research_id,
                plan.title,
                claims,
                sources_by_id,
            )
            dossier.execution_metadata["episodic_memories_saved"] = stored_memories

            duration = round(time.monotonic() - start, 2)
            dossier.execution_metadata["duration_seconds"] = duration

            self.db.update_research_run(
                research_id,
                status=ResearchStatus.completed.value,
                plan_json=plan.model_dump(mode="json"),
                sources_json=[s.model_dump(mode="json") for s in sources],
                claims_json=[c.model_dump(mode="json") for c in claims],
                report_json=dossier.model_dump(mode="json"),
                iteration_count=iterations,
                source_count=len(sources),
                duration_seconds=duration,
                completed_at=utc_now_iso(),
            )
            await emit(
                "research_completed",
                {
                    "status": "completed",
                    "duration_seconds": duration,
                    "source_count": len(sources),
                    "verified_claims": verified_count,
                    "termination_reason": termination_reason,
                },
            )
        except asyncio.CancelledError:
            await self._mark_cancelled(research_id, emit, start)
            raise
        except Exception as exc:
            logger.exception("Research run %s failed: %s", research_id, exc)
            duration = round(time.monotonic() - start, 2)
            msg = str(exc)
            self.db.update_research_run(
                research_id,
                status=ResearchStatus.failed.value,
                error_message=msg[:1000],
                duration_seconds=duration,
                completed_at=utc_now_iso(),
            )
            await emit("research_failed", {"status": "failed", "error": msg[:500]})

    async def _mark_cancelled(
        self, research_id: str, emit: EventCallback, start_time: float
    ) -> None:
        duration = round(time.monotonic() - start_time, 2)
        self.db.update_research_run(
            research_id,
            status=ResearchStatus.cancelled.value,
            duration_seconds=duration,
            completed_at=utc_now_iso(),
        )
        await emit("research_failed", {"status": "cancelled", "error": "Research cancelled by user."})
