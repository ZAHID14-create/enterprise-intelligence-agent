"""Plan-and-Solve task decomposer producing Pydantic-validated ResearchPlan objects."""

from __future__ import annotations

import logging
from typing import Any

from app.guardrails.injection import isolate_untrusted_content
from app.llm.base import LLMClient
from app.llm.prompts import PLANNER_SYSTEM_PROMPT
from app.schemas.research import (
    PlanTask,
    ResearchMode,
    ResearchPlan,
    TaskPriority,
    ToolName,
)

logger = logging.getLogger(__name__)

MODE_TASK_TARGETS = {
    ResearchMode.quick: "3 focused subtasks",
    ResearchMode.standard: "4 to 5 focused subtasks",
    ResearchMode.deep: "6 to 7 comprehensive subtasks",
}


class ResearchPlanner:
    """Decomposes a natural-language enterprise research goal into an executable plan."""

    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    async def create_plan(
        self,
        goal: str,
        mode: ResearchMode,
        sql_schema: dict[str, list[str]],
        indexed_doc_names: list[str],
        episodic_hints: list[dict[str, Any]],
    ) -> ResearchPlan:
        schema_str = "\n".join(
            f"- {table}: {', '.join(cols)}" for table, cols in sql_schema.items()
        ) or "No SQL tables available."
        docs_str = ", ".join(indexed_doc_names[:20]) if indexed_doc_names else "None indexed yet."
        hints_str = (
            "\n".join(
                f"- ({'STALE - re-verify' if h.get('is_stale') else 'recent'}, {h.get('age_days', 0)}d old) {h.get('finding', '')}"
                for h in episodic_hints[:4]
            )
            if episodic_hints
            else "No relevant prior investigations found."
        )

        user_prompt = f"""
Research Goal:
{isolate_untrusted_content(goal, "user_goal", max_chars=2500)}

Requested Depth Mode: {mode.value} ({MODE_TASK_TARGETS[mode]})

Internal SQLite Database Schema:
{schema_str}

Internal Indexed Documents:
{docs_str}

Prior Episodic Memory (treat stale items as needing fresh verification):
{isolate_untrusted_content(hints_str, "episodic_memory", max_chars=2000)}

Return JSON strictly matching:
{{
  "title": "Concise formal title for this research investigation",
  "objective_summary": "1-2 sentence summary of what will be investigated",
  "information_requirements": ["req 1", "req 2"],
  "methodology_notes": "Brief plan strategy",
  "tasks": [
    {{
      "task_id": "T1",
      "title": "Short task title",
      "description": "What specific evidence to gather",
      "priority": "high" | "medium" | "low",
      "depends_on": [],
      "recommended_tools": ["web_search" | "vector_search" | "sql_query"],
      "search_query": "Targeted initial query",
      "completion_criteria": "What constitutes sufficient evidence"
    }}
  ]
}}
""".strip()

        raw = await self.llm.generate_json(
            system_prompt=PLANNER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            temperature=0.15,
            max_tokens=2000,
        )
        return _normalize_plan(raw, goal)


def _normalize_plan(raw: dict[str, Any], goal: str) -> ResearchPlan:
    """Validate and sanitize LLM plan output into a safe DAG without cycles."""
    tasks_raw = raw.get("tasks") or []
    tasks: list[PlanTask] = []
    valid_tool_names = {t.value for t in ToolName}
    valid_priorities = {p.value for p in TaskPriority}

    seen_ids: set[str] = set()
    for idx, item in enumerate(tasks_raw[:8], start=1):
        if not isinstance(item, dict):
            continue
        task_id = str(item.get("task_id") or f"T{idx}").strip()[:16]
        if task_id in seen_ids:
            task_id = f"T{idx}"
        seen_ids.add(task_id)

        raw_tools = item.get("recommended_tools") or ["web_search"]
        tools = [
            ToolName(t)
            for t in raw_tools
            if isinstance(t, str) and t in valid_tool_names
        ] or [ToolName.web_search]

        prio_raw = str(item.get("priority", "medium")).lower()
        priority = TaskPriority(prio_raw) if prio_raw in valid_priorities else TaskPriority.medium

        tasks.append(
            PlanTask(
                task_id=task_id,
                title=str(item.get("title") or f"Investigation Task {idx}")[:200],
                description=str(item.get("description") or goal)[:1000],
                priority=priority,
                depends_on=[str(d) for d in (item.get("depends_on") or []) if isinstance(d, str)],
                recommended_tools=tools,
                search_query=str(item.get("search_query") or goal)[:300],
                completion_criteria=str(
                    item.get("completion_criteria") or "Gather verifiable evidence with source attribution"
                )[:300],
            )
        )

    if not tasks:
        tasks = [
            PlanTask(
                task_id="T1",
                title="Web landscape and vendor research",
                description=f"Collect live web evidence addressing: {goal}",
                priority=TaskPriority.high,
                recommended_tools=[ToolName.web_search],
                search_query=goal[:200],
            ),
            PlanTask(
                task_id="T2",
                title="Internal knowledge base and SQL review",
                description="Inspect internal uploaded documents and enterprise SQLite records for supporting evidence.",
                priority=TaskPriority.high,
                recommended_tools=[ToolName.vector_search, ToolName.sql_query],
                search_query=goal[:200],
            ),
        ]

    # Strip unknown dependencies and prevent self/forward cycles
    ordered_ids: list[str] = []
    for task in tasks:
        task.depends_on = [d for d in task.depends_on if d in ordered_ids and d != task.task_id]
        ordered_ids.append(task.task_id)

    return ResearchPlan(
        title=str(raw.get("title") or f"Intelligence Brief: {goal[:80]}")[:240],
        objective_summary=str(raw.get("objective_summary") or goal)[:800],
        information_requirements=[
            str(r)[:300] for r in (raw.get("information_requirements") or []) if isinstance(r, str)
        ][:10],
        tasks=tasks,
        methodology_notes=str(
            raw.get("methodology_notes")
            or "Plan-and-Solve task decomposition with ReAct tool execution and claim-level citation verification."
        )[:600],
    )
