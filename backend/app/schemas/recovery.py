"""Pydantic schemas for recovery candidates, verification, approval, and rollback."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import (
    CandidateExecutionStatus,
    RecoveryActionType,
    VerificationStatus,
)


class TypedRecoveryAction(BaseModel):
    action_type: RecoveryActionType
    target_file: str = Field(..., description="Relative file path inside project")
    description: str
    # Deterministic operation fields
    search_text: str | None = None
    replace_text: str | None = None
    new_content: str | None = None
    package_name: str | None = None
    version_spec: str | None = None
    git_commit_sha: str | None = None


class VerificationCheckResult(BaseModel):
    check_name: str
    passed: bool
    required: bool = True
    details: str = ""
    output: str = ""
    duration_ms: int = 0


class VerificationReport(BaseModel):
    status: VerificationStatus
    original_failure_resolved: bool = False
    mandatory_checks_passed: bool = False
    regression_failures_count: int = 0
    unexpected_modifications: list[str] = Field(default_factory=list)
    checks: list[VerificationCheckResult] = Field(default_factory=list)
    baseline_exit_code: int | None = None
    candidate_exit_code: int | None = None
    summary: str = ""


class RecoveryCandidateResponse(BaseModel):
    id: str
    investigation_id: str
    title: str
    description: str
    hypothesis_id: str
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    actions: list[TypedRecoveryAction] = Field(default_factory=list)
    unified_diff: str = ""
    proposed_files: list[str] = Field(default_factory=list)
    dependency_changes: list[str] = Field(default_factory=list)
    required_commands: list[str] = Field(default_factory=list)
    expected_result: str = ""
    potential_side_effects: str = ""
    rollback_procedure: str = ""
    execution_status: CandidateExecutionStatus
    verification_status: VerificationStatus
    execution_logs: str = ""
    verification_report: VerificationReport | None = None
    rank_score: float = 0.0
    rank_position: int = 999
    rank_reasons: list[str] = Field(default_factory=list)
    duration_ms: int = 0
    changed_files_count: int = 0
    changed_lines_count: int = 0
    created_at: datetime
    updated_at: datetime


class CandidateSelectionRequest(BaseModel):
    candidate_id: str


class RecoveryApprovalRequest(BaseModel):
    candidate_id: str
    approved: bool
    acknowledge_risks: bool = False
    allow_dependency_spec_changes: bool = True
    notes: str | None = None


class TransactionResponse(BaseModel):
    id: str
    investigation_id: str
    project_id: str
    candidate_id: str
    status: str
    approved_by_user: bool
    approval_timestamp: datetime | None = None
    original_snapshot_hash: str
    backup_dir: str
    original_file_hashes: dict[str, str] = Field(default_factory=dict)
    modified_file_hashes: dict[str, str] = Field(default_factory=dict)
    created_files: list[str] = Field(default_factory=list)
    removed_files: list[str] = Field(default_factory=list)
    applied_changes: list[dict[str, Any]] = Field(default_factory=list)
    post_verification: VerificationReport | None = None
    rollback_reason: str | None = None
    rolled_back_at: datetime | None = None
    created_at: datetime


class RollbackRequest(BaseModel):
    reason: str = "User requested rollback"


class RollbackResponse(BaseModel):
    transaction_id: str
    status: str
    restored_files: list[str] = Field(default_factory=list)
    removed_created_files: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    message: str
