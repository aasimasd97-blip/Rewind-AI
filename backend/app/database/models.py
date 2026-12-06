"""SQLAlchemy ORM models for Rewind AI."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ProjectRecord(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_path: Mapped[str] = mapped_column(Text, nullable=False)
    workspace_path: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(64), default="python")
    framework: Mapped[str] = mapped_column(String(128), default="unknown")
    project_type: Mapped[str] = mapped_column(String(128), default="python_application")
    entry_point: Mapped[str | None] = mapped_column(String(255), nullable=True)
    snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    intelligence_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    investigations: Mapped[list[InvestigationRecord]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class InvestigationRecord(Base):
    __tablename__ = "investigations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="CREATED", nullable=False)
    failing_command: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_traceback: Mapped[str | None] = mapped_column(Text, nullable=True)
    log_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    problem_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    constraints_json: Mapped[str] = mapped_column(Text, default="{}")
    reproduction_json: Mapped[str] = mapped_column(Text, default="{}")
    evidence_json: Mapped[str] = mapped_column(Text, default="[]")
    hypotheses_json: Mapped[str] = mapped_column(Text, default="[]")
    timeline_json: Mapped[str] = mapped_column(Text, default="[]")
    metrics_json: Mapped[str] = mapped_column(Text, default="{}")
    selected_candidate_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    checkpoint_stage: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    project: Mapped[ProjectRecord] = relationship(back_populates="investigations")
    candidates: Mapped[list[CandidateRecord]] = relationship(
        back_populates="investigation", cascade="all, delete-orphan"
    )
    logs: Mapped[list[WorkflowLogRecord]] = relationship(
        back_populates="investigation", cascade="all, delete-orphan"
    )


class CandidateRecord(Base):
    __tablename__ = "candidates"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    investigation_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    hypothesis_id: Mapped[str] = mapped_column(String(64), nullable=False)
    supporting_evidence_ids_json: Mapped[str] = mapped_column(Text, default="[]")
    actions_json: Mapped[str] = mapped_column(Text, default="[]")
    unified_diff: Mapped[str] = mapped_column(Text, default="")
    proposed_files_json: Mapped[str] = mapped_column(Text, default="[]")
    dependency_changes_json: Mapped[str] = mapped_column(Text, default="[]")
    required_commands_json: Mapped[str] = mapped_column(Text, default="[]")
    expected_result: Mapped[str] = mapped_column(Text, default="")
    potential_side_effects: Mapped[str] = mapped_column(Text, default="")
    rollback_procedure: Mapped[str] = mapped_column(Text, default="")
    execution_status: Mapped[str] = mapped_column(String(32), default="PENDING")
    verification_status: Mapped[str] = mapped_column(
        String(32), default="Insufficient verification"
    )
    execution_logs: Mapped[str] = mapped_column(Text, default="")
    verification_report_json: Mapped[str] = mapped_column(Text, default="{}")
    rank_score: Mapped[float] = mapped_column(Float, default=0.0)
    rank_position: Mapped[int] = mapped_column(Integer, default=999)
    rank_reasons_json: Mapped[str] = mapped_column(Text, default="[]")
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    changed_files_count: Mapped[int] = mapped_column(Integer, default=0)
    changed_lines_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    investigation: Mapped[InvestigationRecord] = relationship(back_populates="candidates")


class RecoveryTransactionRecord(Base):
    __tablename__ = "recovery_transactions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    investigation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    project_id: Mapped[str] = mapped_column(String(64), nullable=False)
    candidate_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="APPLIED", nullable=False)
    approved_by_user: Mapped[bool] = mapped_column(Boolean, default=False)
    approval_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    original_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    backup_dir: Mapped[str] = mapped_column(Text, nullable=False)
    original_file_hashes_json: Mapped[str] = mapped_column(Text, default="{}")
    modified_file_hashes_json: Mapped[str] = mapped_column(Text, default="{}")
    created_files_json: Mapped[str] = mapped_column(Text, default="[]")
    removed_files_json: Mapped[str] = mapped_column(Text, default="[]")
    applied_changes_json: Mapped[str] = mapped_column(Text, default="[]")
    post_verification_json: Mapped[str] = mapped_column(Text, default="{}")
    rollback_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    rolled_back_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WorkflowLogRecord(Base):
    __tablename__ = "workflow_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    investigation_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False
    )
    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    level: Mapped[str] = mapped_column(String(16), default="INFO")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details_json: Mapped[str] = mapped_column(Text, default="{}")
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    investigation: Mapped[InvestigationRecord] = relationship(back_populates="logs")


class RecoveryMemoryRecord(Base):
    __tablename__ = "recovery_memory"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    error_signature: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    error_type: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    project_type: Mapped[str] = mapped_column(String(128), default="python_application")
    framework: Mapped[str] = mapped_column(String(128), default="unknown")
    dependency_versions_json: Mapped[str] = mapped_column(Text, default="{}")
    root_cause_summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_summary: Mapped[str] = mapped_column(Text, default="")
    recovery_strategy_json: Mapped[str] = mapped_column(Text, default="{}")
    verification_results_json: Mapped[str] = mapped_column(Text, default="{}")
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    source_investigation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AppSettingRecord(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
