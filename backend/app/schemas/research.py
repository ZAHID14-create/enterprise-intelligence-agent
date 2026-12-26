"""Pydantic schemas for research plans, agent execution, citations, SSE events, and dossiers."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class ResearchMode(str, Enum):
    quick = "quick"
    standard = "standard"
    deep = "deep"


class ResearchStatus(str, Enum):
    pending = "pending"
    planning = "planning"
    executing = "executing"
    verifying = "verifying"
    synthesizing = "synthesizing"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class ToolName(str, Enum):
    web_search = "web_search"
    vector_search = "vector_search"
    sql_query = "sql_query"


class TaskPriority(str, Enum):
    high = "high"
    medium = "medium"
    low = "low"


class TaskStatus(str, Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"
    skipped = "skipped"


class ResearchStartRequest(BaseModel):
    goal: str = Field(..., min_length=10, max_length=2000, description="Enterprise research objective")
    mode: ResearchMode = Field(default=ResearchMode.standard)
    max_iterations: Optional[int] = Field(default=None, ge=1, le=40)
    use_episodic_memory: bool = Field(default=True)
    document_ids: Optional[list[str]] = Field(
        default=None, description="Optional filter to limit internal RAG search to specific documents"
    )


class PlanTask(BaseModel):
    task_id: str = Field(..., description="Unique subtask identifier, e.g. T1")
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=5, max_length=1000)
    priority: TaskPriority = TaskPriority.medium
    depends_on: list[str] = Field(default_factory=list)
    recommended_tools: list[ToolName] = Field(default_factory=lambda: [ToolName.web_search])
    search_query: str = Field(default="")
    completion_criteria: str = Field(default="Gather verifiable evidence with source attribution")
    status: TaskStatus = TaskStatus.pending
    attempts: int = 0
    summary: Optional[str] = None
    error: Optional[str] = None


class ResearchPlan(BaseModel):
    title: str = Field(..., min_length=3, max_length=240)
    objective_summary: str
    information_requirements: list[str] = Field(default_factory=list)
    tasks: list[PlanTask] = Field(..., min_length=1, max_length=12)
    methodology_notes: str = Field(default="")


class SourceReference(BaseModel):
    source_id: str = Field(..., description="Display identifier, e.g. 'Source 1'")
    source_type: Literal["web", "document", "sql", "episodic_memory"]
    title: str
    url: Optional[str] = None
    document_id: Optional[str] = None
    document_name: Optional[str] = None
    chunk_id: Optional[str] = None
    page_number: Optional[int] = None
    sql_query: Optional[str] = None
    snippet: str = ""
    published_date: Optional[str] = None
    retrieved_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    relevance_score: Optional[float] = None
    is_stale: bool = False


class ClaimVerification(BaseModel):
    claim_id: str
    statement: str
    verification_status: Literal["verified", "partially_supported", "unsupported", "conflicting"]
    confidence: float = Field(ge=0.0, le=1.0)
    source_ids: list[str] = Field(default_factory=list)
    notes: str = ""


class ComparativeRow(BaseModel):
    entity: str
    attributes: dict[str, str]


class ComparativeTable(BaseModel):
    title: str
    columns: list[str]
    rows: list[ComparativeRow]


class IntelligenceDossier(BaseModel):
    title: str
    executive_summary: str
    research_objective: str
    investigation_methodology: str
    key_findings: list[str] = Field(default_factory=list)
    detailed_analysis: str = ""
    comparative_tables: list[ComparativeTable] = Field(default_factory=list)
    pricing_analysis: str = ""
    security_compliance_analysis: str = ""
    risks_and_limitations: list[str] = Field(default_factory=list)
    conflicting_information: list[str] = Field(default_factory=list)
    verified_conclusions: list[str] = Field(default_factory=list)
    unverified_or_missing: list[str] = Field(default_factory=list)
    references: list[SourceReference] = Field(default_factory=list)
    claims: list[ClaimVerification] = Field(default_factory=list)
    execution_metadata: dict[str, Any] = Field(default_factory=dict)
    markdown: str = ""


class SSEEvent(BaseModel):
    event: str
    research_id: str
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    data: dict[str, Any] = Field(default_factory=dict)


class ResearchStartResponse(BaseModel):
    research_id: str
    status: ResearchStatus
    message: str


class ResearchDetailResponse(BaseModel):
    research_id: str
    goal: str
    mode: str
    status: ResearchStatus
    llm_provider: Optional[str] = None
    llm_model: Optional[str] = None
    plan: Optional[ResearchPlan] = None
    sources: list[SourceReference] = Field(default_factory=list)
    claims: list[ClaimVerification] = Field(default_factory=list)
    report: Optional[IntelligenceDossier] = None
    events: list[dict[str, Any]] = Field(default_factory=list)
    error_message: Optional[str] = None
    iteration_count: int = 0
    source_count: int = 0
    duration_seconds: float = 0.0
    created_at: str
    updated_at: str
    completed_at: Optional[str] = None
