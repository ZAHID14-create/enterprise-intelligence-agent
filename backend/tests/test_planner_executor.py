"""Tests for Planner, ReAct Executor, failure recovery, cancellation, and Fact Verifier."""

from __future__ import annotations

import asyncio

from app.agent.executor import ReActExecutor
from app.agent.planner import ResearchPlanner
from app.agent.synthesizer import _scrub_invalid_citations
from app.agent.verifier import FactVerifier
from app.memory.working_memory import WorkingMemory
from app.schemas.research import PlanTask, ResearchMode, ResearchPlan, SourceReference, ToolName
from app.tools.base import BaseTool, ToolResult
from app.tools.registry import ToolRegistry
from app.tools.sql_tool import ReadOnlySQLTool
from tests.conftest import ScriptedMockLLM


class FailingTool(BaseTool):
    name = "web_search"
    description = "Always fails to verify retry & fallback."
    argument_hint = '{"query": "..."}'

    def __init__(self) -> None:
        self.calls = 0

    async def execute(self, **kwargs) -> ToolResult:
        self.calls += 1
        raise RuntimeError("Simulated upstream 503 outage")


async def test_planner_generates_valid_pydantic_plan(temp_env):
    llm = ScriptedMockLLM()
    planner = ResearchPlanner(llm)
    plan = await planner.create_plan(
        goal="Compare Adyen, Tink, and TrueLayer API pricing and security.",
        mode=ResearchMode.standard,
        sql_schema={"fintech_vendors": ["vendor_name (TEXT)"]},
        indexed_doc_names=["eu_fintech_vendor_review.md"],
        episodic_hints=[],
    )
    assert len(plan.tasks) == 2
    assert plan.tasks[1].depends_on == ["T1"]


async def test_executor_does_not_use_unrelated_sql_fallback(temp_env):
    failing_web = FailingTool()
    sql_tool = ReadOnlySQLTool(temp_env["settings"].enterprise_db_path)
    registry = ToolRegistry([failing_web, sql_tool])

    plan = ResearchPlan(
        title="Fallback Recovery Test",
        objective_summary="Ensure SQL fallback rescues web outage.",
        tasks=[
            PlanTask(
                task_id="T1",
                title="Vendor check",
                description="Search vendor details.",
                recommended_tools=[ToolName.web_search],
                search_query="Adyen enterprise",
            )
        ],
    )
    llm = ScriptedMockLLM(
        responses=[
            '{"action":"web_search","arguments":{"query":"Adyen"},"brief_rationale":"Try web."}',
            '{"action":"complete_task","arguments":{},"brief_rationale":"Done."}',
        ]
    )
    events: list[str] = []

    async def _emit(evt: str, data: dict):
        events.append(evt)

    executor = ReActExecutor(
        llm=llm,
        tool_registry=registry,
        sql_schema=sql_tool.get_schema_summary(),
        max_iterations=5,
        max_tool_retries=1,
    )
    sources, iterations, reason = await executor.execute_plan(
        plan=plan,
        goal="Check Adyen",
        memory=WorkingMemory("Check Adyen"),
        emit=_emit,
        cancel_event=asyncio.Event(),
    )
    assert failing_web.calls == 2
    assert sources == []
    assert reason == "insufficient_evidence"
    assert iterations >= 1


async def test_executor_respects_cancellation(temp_env):
    sql_tool = ReadOnlySQLTool(temp_env["settings"].enterprise_db_path)
    registry = ToolRegistry([sql_tool])
    cancel = asyncio.Event()
    cancel.set()

    executor = ReActExecutor(
        llm=ScriptedMockLLM(),
        tool_registry=registry,
        sql_schema={},
        max_iterations=5,
    )
    plan = ResearchPlan(
        title="Cancel Test",
        objective_summary="Should cancel immediately.",
        tasks=[PlanTask(task_id="T1", title="Task 1", description="Never runs.")],
    )

    async def _noop(evt: str, data: dict):
        pass

    _, iterations, reason = await executor.execute_plan(
        plan=plan,
        goal="Test cancel",
        memory=WorkingMemory("Test cancel"),
        emit=_noop,
        cancel_event=cancel,
    )
    assert reason == "cancelled"
    assert iterations == 0


async def test_verifier_downgrades_fabricated_sources():
    llm = ScriptedMockLLM()
    verifier = FactVerifier(llm)
    sources = [
        SourceReference(
            source_id="Source 1",
            source_type="sql",
            title="Vendor Table",
            sql_query="SELECT * FROM fintech_vendors",
            snippet="Adyen | Amsterdam, Netherlands",
        )
    ]
    claims, _, _ = await verifier.verify_sources("Where is Adyen headquartered?", sources)
    c1 = next(c for c in claims if c.claim_id == "C1")
    c2 = next(c for c in claims if c.claim_id == "C2")
    assert c1.verification_status == "verified"
    assert c1.source_ids == ["Source 1"]
    assert c2.verification_status == "unsupported"
    assert c2.source_ids == []

    scrubbed = _scrub_invalid_citations("Valid [Source 1] and bogus [Source 99].", {"Source 1"})
    assert "[Source 1]" in scrubbed
    assert "[Source 99]" not in scrubbed
