"""ORM-to-Pydantic serialization helpers."""

from __future__ import annotations

import json

from app.database.models import (
    CandidateRecord,
    InvestigationRecord,
    ProjectRecord,
    RecoveryMemoryRecord,
    RecoveryTransactionRecord,
    WorkflowLogRecord,
)
from app.schemas.common import (
    CandidateExecutionStatus,
    VerificationStatus,
    WorkflowState,
)
from app.schemas.investigation import (
    EvidenceItem,
    InvestigationConstraints,
    InvestigationMetrics,
    InvestigationResponse,
    ReproductionResult,
    RootCauseHypothesis,
    TimelineEvent,
    WorkflowLogEntry,
)
from app.schemas.memory import RecoveryMemoryItem
from app.schemas.project import ProjectIntelligenceReport, ProjectResponse
from app.schemas.recovery import (
    RecoveryCandidateResponse,
    TransactionResponse,
    TypedRecoveryAction,
    VerificationReport,
)


def serialize_project(rec: ProjectRecord) -> ProjectResponse:
    return ProjectResponse(
        id=rec.id,
        name=rec.name,
        source_type=rec.source_type,
        source_path=rec.source_path,
        workspace_path=rec.workspace_path,
        language=rec.language,
        framework=rec.framework,
        project_type=rec.project_type,
        entry_point=rec.entry_point,
        snapshot_hash=rec.snapshot_hash,
        intelligence=ProjectIntelligenceReport.model_validate_json(
            rec.intelligence_json or "{}"
        ),
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


def serialize_investigation(
    rec: InvestigationRecord, project_name: str | None = None
) -> InvestigationResponse:
    repro = (
        ReproductionResult.model_validate_json(rec.reproduction_json)
        if rec.reproduction_json and rec.reproduction_json != "{}"
        else None
    )
    return InvestigationResponse(
        id=rec.id,
        project_id=rec.project_id,
        project_name=project_name or (rec.project.name if rec.project else None),
        status=WorkflowState(rec.status),
        failing_command=rec.failing_command,
        error_traceback=rec.error_traceback,
        log_excerpt=rec.log_excerpt,
        problem_description=rec.problem_description,
        constraints=InvestigationConstraints.model_validate_json(
            rec.constraints_json or "{}"
        ),
        reproduction=repro,
        evidence=[
            EvidenceItem.model_validate(e)
            for e in json.loads(rec.evidence_json or "[]")
        ],
        hypotheses=[
            RootCauseHypothesis.model_validate(h)
            for h in json.loads(rec.hypotheses_json or "[]")
        ],
        timeline=[
            TimelineEvent.model_validate(t)
            for t in json.loads(rec.timeline_json or "[]")
        ],
        metrics=InvestigationMetrics.model_validate_json(rec.metrics_json or "{}"),
        selected_candidate_id=rec.selected_candidate_id,
        checkpoint_stage=rec.checkpoint_stage,
        error_message=rec.error_message,
        cancel_requested=rec.cancel_requested,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
        completed_at=rec.completed_at,
    )


def serialize_candidate(rec: CandidateRecord) -> RecoveryCandidateResponse:
    ver = (
        VerificationReport.model_validate_json(rec.verification_report_json)
        if rec.verification_report_json and rec.verification_report_json != "{}"
        else None
    )
    return RecoveryCandidateResponse(
        id=rec.id,
        investigation_id=rec.investigation_id,
        title=rec.title,
        description=rec.description,
        hypothesis_id=rec.hypothesis_id,
        supporting_evidence_ids=json.loads(
            rec.supporting_evidence_ids_json or "[]"
        ),
        actions=[
            TypedRecoveryAction.model_validate(a)
            for a in json.loads(rec.actions_json or "[]")
        ],
        unified_diff=rec.unified_diff,
        proposed_files=json.loads(rec.proposed_files_json or "[]"),
        dependency_changes=json.loads(rec.dependency_changes_json or "[]"),
        required_commands=json.loads(rec.required_commands_json or "[]"),
        expected_result=rec.expected_result,
        potential_side_effects=rec.potential_side_effects,
        rollback_procedure=rec.rollback_procedure,
        execution_status=CandidateExecutionStatus(rec.execution_status),
        verification_status=VerificationStatus(rec.verification_status),
        execution_logs=rec.execution_logs,
        verification_report=ver,
        rank_score=rec.rank_score,
        rank_position=rec.rank_position,
        rank_reasons=json.loads(rec.rank_reasons_json or "[]"),
        duration_ms=rec.duration_ms,
        changed_files_count=rec.changed_files_count,
        changed_lines_count=rec.changed_lines_count,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


def serialize_transaction(rec: RecoveryTransactionRecord) -> TransactionResponse:
    post_ver = (
        VerificationReport.model_validate_json(rec.post_verification_json)
        if rec.post_verification_json and rec.post_verification_json != "{}"
        else None
    )
    return TransactionResponse(
        id=rec.id,
        investigation_id=rec.investigation_id,
        project_id=rec.project_id,
        candidate_id=rec.candidate_id,
        status=rec.status,
        approved_by_user=rec.approved_by_user,
        approval_timestamp=rec.approval_timestamp,
        original_snapshot_hash=rec.original_snapshot_hash,
        backup_dir=rec.backup_dir,
        original_file_hashes=json.loads(rec.original_file_hashes_json or "{}"),
        modified_file_hashes=json.loads(rec.modified_file_hashes_json or "{}"),
        created_files=json.loads(rec.created_files_json or "[]"),
        removed_files=json.loads(rec.removed_files_json or "[]"),
        applied_changes=json.loads(rec.applied_changes_json or "[]"),
        post_verification=post_ver,
        rollback_reason=rec.rollback_reason,
        rolled_back_at=rec.rolled_back_at,
        created_at=rec.created_at,
    )


def serialize_log(rec: WorkflowLogRecord) -> WorkflowLogEntry:
    return WorkflowLogEntry(
        id=rec.id,
        stage=rec.stage,
        level=rec.level,
        message=rec.message,
        details=json.loads(rec.details_json or "{}"),
        timestamp=rec.timestamp,
    )


def serialize_memory(rec: RecoveryMemoryRecord) -> RecoveryMemoryItem:
    return RecoveryMemoryItem(
        id=rec.id,
        error_signature=rec.error_signature,
        error_type=rec.error_type,
        project_type=rec.project_type,
        framework=rec.framework,
        dependency_versions=json.loads(rec.dependency_versions_json or "{}"),
        root_cause_summary=rec.root_cause_summary,
        evidence_summary=rec.evidence_summary,
        recovery_strategy=json.loads(rec.recovery_strategy_json or "{}"),
        verification_results=json.loads(rec.verification_results_json or "{}"),
        outcome=rec.outcome,
        duration_ms=rec.duration_ms,
        source_investigation_id=rec.source_investigation_id,
        created_at=rec.created_at,
    )
