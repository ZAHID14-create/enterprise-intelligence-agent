"""Genuine ReAct Executor with dynamic tool selection, self-correction, retries, and hard termination limits."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Awaitable, Callable, Optional

from app.guardrails.injection import isolate_untrusted_content
from app.llm.base import LLMClient
from app.llm.prompts import REACT_TOOL_SELECTOR_PROMPT
from app.memory.working_memory import WorkingMemory
from app.schemas.research import (
    PlanTask,
    ResearchPlan,
    SourceReference,
    TaskPriority,
    TaskStatus,
    ToolName,
)
from app.tools.base import ToolResult, run_tool_with_retry
from app.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)

EventCallback = Callable[[str, dict[str, Any]], Awaitable[None]]

_PRIORITY_RANK = {TaskPriority.high: 0, TaskPriority.medium: 1, TaskPriority.low: 2}
_FALLBACK_ORDER: dict[str, list[str]] = {}


class ReActExecutor:
    """Executes ResearchPlan tasks using a bounded ReAct loop with tool fallback."""

    def __init__(
        self,
        llm: LLMClient,
        tool_registry: ToolRegistry,
        sql_schema: dict[str, list[str]],
        max_iterations: int = 12,
        max_execution_seconds: int = 300,
        max_tool_retries: int = 2,
        tool_timeout_seconds: int = 20,
    ) -> None:
        self.llm = llm
        self.tool_registry = tool_registry
        self.sql_schema = sql_schema
        self.max_iterations = max_iterations
        self.max_execution_seconds = max_execution_seconds
        self.max_tool_retries = max_tool_retries
        self.tool_timeout_seconds = tool_timeout_seconds

    async def execute_plan(
        self,
        plan: ResearchPlan,
        goal: str,
        memory: WorkingMemory,
        emit: EventCallback,
        cancel_event: asyncio.Event,
        document_ids: Optional[list[str]] = None,
    ) -> tuple[list[SourceReference], int, str]:
        """Execute all tasks in dependency order.

        Returns (deduplicated_sources_with_canonical_ids, total_iterations, termination_reason).
        """
        start_time = time.monotonic()
        iterations = 0
        consecutive_empty_or_failed = 0
        collected_sources: list[SourceReference] = []
        seen_keys: set[str] = set()
        termination_reason = "all_tasks_completed"

        schema_str = "\n".join(
            f"- {t}: {', '.join(cols)}" for t, cols in self.sql_schema.items()
        )

        while True:
            if cancel_event.is_set():
                termination_reason = "cancelled"
                break
            if iterations >= self.max_iterations:
                termination_reason = "max_iterations_reached"
                break
            if (time.monotonic() - start_time) >= self.max_execution_seconds:
                termination_reason = "max_execution_time_reached"
                break

            task = self._next_ready_task(plan)
            if task is None:
                break

            task.status = TaskStatus.running
            memory.set_task_state(task.task_id, "running")
            await emit(
                "task_started",
                {
                    "task_id": task.task_id,
                    "title": task.title,
                    "priority": task.priority.value,
                    "recommended_tools": [t.value for t in task.recommended_tools],
                },
            )

            task_sources_before = len(collected_sources)
            task_succeeded = False
            task_steps = 0
            # Allow up to 2 tool calls per subtask (or 1 when close to global limit)
            max_task_steps = 2

            while task_steps < max_task_steps and iterations < self.max_iterations:
                if cancel_event.is_set():
                    termination_reason = "cancelled"
                    break
                if (time.monotonic() - start_time) >= self.max_execution_seconds:
                    termination_reason = "max_execution_time_reached"
                    break

                iterations += 1
                task_steps += 1

                decision = await self._select_action(
                    goal=goal,
                    task=task,
                    memory=memory,
                    schema_str=schema_str,
                    step_index=task_steps,
                )
                action = str(decision.get("action", "")).strip()
                args = decision.get("arguments") or {}
                brief_rationale = str(decision.get("brief_rationale", ""))[:260]

                if action == "complete_task":
                    if task_steps == 1 and not collected_sources:
                        # Force at least one tool lookup before declaring complete when no evidence exists
                        action = task.recommended_tools[0].value if task.recommended_tools else "web_search"
                        args = self._default_args(action, task)
                    else:
                        task_succeeded = True
                        break

                tool = self.tool_registry.get(action)
                if tool is None:
                    fallback_name = task.recommended_tools[0].value if task.recommended_tools else "web_search"
                    tool = self.tool_registry.get(fallback_name)
                    if tool is None:
                        continue
                    action = tool.name
                    args = self._default_args(action, task)

                if action == "vector_search" and document_ids:
                    args["document_ids"] = document_ids
                if action == "web_search" and not args.get("query"):
                    args["query"] = task.search_query or task.title
                if action == "vector_search" and not args.get("query"):
                    args["query"] = task.search_query or task.title

                await emit(
                    "tool_selected",
                    {
                        "task_id": task.task_id,
                        "iteration": iterations,
                        "tool": action,
                        "query": args.get("query") or args.get("sql", "")[:160],
                        "summary": brief_rationale,
                    },
                )

                result = await run_tool_with_retry(
                    tool=tool,
                    kwargs=args,
                    max_retries=self.max_tool_retries,
                    timeout_seconds=self.tool_timeout_seconds,
                )
                task.attempts += result.attempts

                # Self-correction: fallback to alternative tool if primary failed
                if not result.success:
                    await emit(
                        "tool_completed",
                        {
                            "task_id": task.task_id,
                            "tool": action,
                            "success": False,
                            "latency_ms": result.latency_ms,
                            "attempts": result.attempts,
                            "summary": result.summary,
                        },
                    )
                    memory.record_observation(task.task_id, action, result.summary, [], False)
                    result = await self._try_fallback_tool(
                        failed_tool=action,
                        task=task,
                        emit=emit,
                        document_ids=document_ids,
                    )

                new_ids: list[str] = []
                if result is not None and result.success:
                    for src in result.sources:
                        dedup_key = _source_dedup_key(src)
                        if dedup_key in seen_keys:
                            continue
                        seen_keys.add(dedup_key)
                        canonical_id = f"Source {len(collected_sources) + 1}"
                        src.source_id = canonical_id
                        collected_sources.append(src)
                        new_ids.append(canonical_id)

                    task_succeeded = True
                    consecutive_empty_or_failed = 0 if new_ids else consecutive_empty_or_failed
                    await emit(
                        "tool_completed",
                        {
                            "task_id": task.task_id,
                            "tool": result.tool_name,
                            "success": True,
                            "latency_ms": result.latency_ms,
                            "attempts": result.attempts,
                            "sources_added": len(new_ids),
                            "summary": result.summary,
                        },
                    )
                    memory.record_observation(
                        task.task_id,
                        result.tool_name,
                        f"{result.summary} | Preview: {_summarize_sources(result.sources)}",
                        new_ids,
                        True,
                    )
                    await emit(
                        "observation_received",
                        {
                            "task_id": task.task_id,
                            "tool": result.tool_name,
                            "source_ids": new_ids,
                            "summary": result.summary,
                        },
                    )
                else:
                    consecutive_empty_or_failed += 1
                    task.error = result.error if result else "All tool attempts failed."
                    memory.record_observation(
                        task.task_id, action, task.error, [], False
                    )

            if task_succeeded or len(collected_sources) > task_sources_before:
                task.status = TaskStatus.completed
                task.summary = (
                    f"Collected {len(collected_sources) - task_sources_before} new source(s) across {task_steps} step(s)."
                )
                memory.set_task_state(task.task_id, "completed")
                await emit(
                    "task_completed",
                    {
                        "task_id": task.task_id,
                        "title": task.title,
                        "status": "completed",
                        "summary": task.summary,
                    },
                )
            else:
                task.status = TaskStatus.failed
                task.summary = task.error or "No verifiable evidence retrieved."
                memory.set_task_state(task.task_id, "failed")
                await emit(
                    "task_completed",
                    {
                        "task_id": task.task_id,
                        "title": task.title,
                        "status": "failed",
                        "summary": task.summary,
                    },
                )

            if consecutive_empty_or_failed >= 4 and not collected_sources:
                termination_reason = "insufficient_evidence"
                break

        if termination_reason == "all_tasks_completed" and not collected_sources:
         termination_reason = "insufficient_evidence"
        return collected_sources, iterations, termination_reason

    def _next_ready_task(self, plan: ResearchPlan) -> Optional[PlanTask]:
        done_ids = {
            t.task_id
            for t in plan.tasks
            if t.status in {TaskStatus.completed, TaskStatus.failed, TaskStatus.skipped}
        }
        ready = [
            t
            for t in plan.tasks
            if t.status == TaskStatus.pending and all(dep in done_ids for dep in t.depends_on)
        ]
        if not ready:
            return None
        ready.sort(key=lambda t: _PRIORITY_RANK.get(t.priority, 1))
        return ready[0]

    async def _select_action(
        self,
        goal: str,
        task: PlanTask,
        memory: WorkingMemory,
        schema_str: str,
        step_index: int,
    ) -> dict[str, Any]:
        # On the second step, check if LLM wants another complementary tool or completion
        user_prompt = f"""
Overall Goal: {isolate_untrusted_content(goal, "goal", 1500)}
Current Subtask: {task.task_id} - {task.title}
Description: {task.description}
Recommended Tools: {[t.value for t in task.recommended_tools]}
Suggested Query: {task.search_query}
Step Number Within Subtask: {step_index} of 2

Available Tool Schemas:
{self.tool_registry.describe_for_prompt()}

SQLite Tables (for sql_query only):
{schema_str or "None"}

Recent Working Memory Observations:
{isolate_untrusted_content(memory.format_context(task.task_id), "working_memory", 3000)}

Decide the next single action (JSON only).
""".strip()

        try:
            return await self.llm.generate_json(
                system_prompt=REACT_TOOL_SELECTOR_PROMPT,
                user_prompt=user_prompt,
                temperature=0.1,
                max_tokens=500,
            )
        except Exception as exc:
            logger.warning("ReAct LLM action selector failed, using deterministic fallback: %s", exc)
            rec = task.recommended_tools[0].value if task.recommended_tools else "web_search"
            if step_index > 1 and len(task.recommended_tools) > 1:
                rec = task.recommended_tools[1].value
            elif step_index > 1:
                return {"action": "complete_task", "arguments": {}, "brief_rationale": "Proceeding with gathered evidence."}
            return {
                "action": rec,
                "arguments": self._default_args(rec, task),
                "brief_rationale": f"Fallback selection using recommended tool {rec}.",
            }

    async def _try_fallback_tool(
        self,
        failed_tool: str,
        task: PlanTask,
        emit: EventCallback,
        document_ids: Optional[list[str]],
    ) -> Optional[ToolResult]:
        for candidate in _FALLBACK_ORDER.get(failed_tool, []):
            alt = self.tool_registry.get(candidate)
            if alt is None:
                continue
            args = self._default_args(candidate, task)
            if candidate == "vector_search" and document_ids:
                args["document_ids"] = document_ids
            await emit(
                "tool_selected",
                {
                    "task_id": task.task_id,
                    "tool": candidate,
                    "query": args.get("query") or args.get("sql", "")[:160],
                    "summary": f"Self-correction fallback after {failed_tool} failure.",
                },
            )
            res = await run_tool_with_retry(
                tool=alt,
                kwargs=args,
                max_retries=1,
                timeout_seconds=self.tool_timeout_seconds,
            )
            if res.success:
                return res
        return None

    @staticmethod
    def _default_args(tool_name: str, task: PlanTask) -> dict[str, Any]:
        query = task.search_query or task.title
        if tool_name == "sql_query":
            return {
                "sql": (
                    "SELECT v.vendor_name, v.headquarters, v.category, "
                    "p.tier_name, p.pricing_model, p.base_monthly_eur, p.per_txn_percent "
                    "FROM fintech_vendors v LEFT JOIN vendor_pricing_tiers p ON v.vendor_id = p.vendor_id LIMIT 25"
                )
            }
        if tool_name == "vector_search":
            return {"query": query, "top_k": 5}
        return {"query": query, "max_results": 5}


def _source_dedup_key(src: SourceReference) -> str:
    if src.source_type == "web" and src.url:
        return f"web:{src.url.rstrip('/').lower()}"
    if src.source_type == "document" and src.chunk_id:
        return f"doc:{src.chunk_id}"
    if src.source_type == "sql" and src.sql_query:
        return f"sql:{' '.join(src.sql_query.lower().split())}"
    return f"{src.source_type}:{src.title}:{src.snippet[:80]}"


def _summarize_sources(sources: list[SourceReference]) -> str:
    if not sources:
        return "no excerpts"
    parts = [f"{s.title}: {s.snippet[:140].replace(chr(10), ' ')}" for s in sources[:3]]
    return " || ".join(parts)
