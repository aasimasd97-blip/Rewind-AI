"""Pydantic schemas for investigations, evidence, hypotheses, and timelines."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import WorkflowState


class InvestigationConstraints(BaseModel):
    timeout_seconds: int = Field(default=60, ge=5, le=300)
    max_candidates: int = Field(default=3, ge=1, le=5)
    max_parallel_candidates: int = Field(default=2, ge=1, le=4)
    allow_network_install: bool = False
    approved_command: bool = False
    preferred_model: str | None = None
    run_git_bisect: bool = False


class InvestigationCreateRequest(BaseModel):
    project_id: str
    failing_command: str | None = None
    error_traceback: str | None = None
    log_excerpt: str | None = None
    problem_description: str | None = None
    constraints: InvestigationConstraints = Field(default_factory=InvestigationConstraints)


class ReproductionResult(BaseModel):
    reproduced: bool
    status: str  # "reproduced" | "not_reproducible" | "blocked" | "timed_out" | "error"
    command: str | None = None
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    traceback: str | None = None
    duration_ms: int = 0
    timed_out: bool = False
    isolation_mode: str = "docker"
    blocked_reason: str | None = None
    runtime_metadata: dict[str, Any] = Field(default_factory=dict)


class EvidenceItem(BaseModel):
    evidence_id: str
    source: str
    line_number: int | None = None
    observation: str
    category: str
    error_type: str | None = None
    timestamp: str
    raw_snippet: str | None = None


class RootCauseHypothesis(BaseModel):
    hypothesis_id: str
    cause_description: str
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradictory_evidence: list[str] = Field(default_factory=list)
    proposed_verification_method: str
    investigation_status: str  # "verified" | "plausible" | "unverified" | "refuted"
    affected_files: list[str] = Field(default_factory=list)
    related_dependencies: list[str] = Field(default_factory=list)
    triggering_change: str | None = None
    confidence_source: str = "deterministic"  # "deterministic" | "llm_assisted" | "memory_matched"


class TimelineEvent(BaseModel):
    event_id: str
    timestamp: str
    event_type: str
    title: str
    description: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class InvestigationMetrics(BaseModel):
    investigation_duration_ms: int = 0
    reproduction_duration_ms: int = 0
    candidate_execution_total_ms: int = 0
    llm_requests: int = 0
    llm_prompt_tokens: int = 0
    llm_completion_tokens: int = 0
    llm_total_tokens: int = 0
    verified_candidates_count: int = 0
    failed_candidates_count: int = 0


class WorkflowLogEntry(BaseModel):
    id: int
    stage: str
    level: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime


class InvestigationResponse(BaseModel):
    id: str
    project_id: str
    project_name: str | None = None
    status: WorkflowState
    failing_command: str | None
    error_traceback: str | None
    log_excerpt: str | None
    problem_description: str | None
    constraints: InvestigationConstraints
    reproduction: ReproductionResult | None = None
    evidence: list[EvidenceItem] = Field(default_factory=list)
    hypotheses: list[RootCauseHypothesis] = Field(default_factory=list)
    timeline: list[TimelineEvent] = Field(default_factory=list)
    metrics: InvestigationMetrics = Field(default_factory=InvestigationMetrics)
    selected_candidate_id: str | None = None
    checkpoint_stage: str | None = None
    error_message: str | None = None
    cancel_requested: bool = False
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None
