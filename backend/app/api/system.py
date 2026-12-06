"""System health, Docker status, Groq status, operational metrics, and settings endpoints."""

from __future__ import annotations

import json
import shutil
import sys

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import __version__
from app.config import get_settings
from app.database.models import (
    AppSettingRecord,
    InvestigationRecord,
    ProjectRecord,
    RecoveryMemoryRecord,
    RecoveryTransactionRecord,
)
from app.database.session import get_db
from app.engines.sandbox import SandboxExecutionEngine
from app.llm.groq_client import GroqClientService
from app.schemas.common import WorkflowState
from app.schemas.investigation import InvestigationMetrics
from app.schemas.system import (
    DockerStatusResponse,
    GroqStatusResponse,
    OperationalStatsResponse,
    SettingsResponse,
    SettingsUpdateRequest,
    SystemHealthResponse,
)


router = APIRouter(prefix="/api/system", tags=["system"])
sandbox_engine = SandboxExecutionEngine()
groq_client = GroqClientService()


def _load_settings_map(db: Session) -> dict[str, object]:
    rows = db.query(AppSettingRecord).all()
    return {r.key: json.loads(r.value_json) for r in rows}


def _effective_settings(db: Session) -> SettingsResponse:
    base = get_settings()
    stored = _load_settings_map(db)
    return SettingsResponse(
        groq_default_model=str(stored.get("groq_default_model", base.groq_default_model)),
        groq_fallback_model=str(stored.get("groq_fallback_model", base.groq_fallback_model)),
        sandbox_timeout_seconds=int(
            stored.get("sandbox_timeout_seconds", base.rewind_sandbox_timeout_seconds)
        ),
        sandbox_memory_limit=str(
            stored.get("sandbox_memory_limit", base.rewind_sandbox_memory_limit)
        ),
        sandbox_cpu_quota=int(
            stored.get("sandbox_cpu_quota", base.rewind_sandbox_cpu_quota)
        ),
        max_recovery_attempts=int(
            stored.get("max_recovery_attempts", base.rewind_max_recovery_attempts)
        ),
        max_parallel_candidates=int(
            stored.get("max_parallel_candidates", base.rewind_max_parallel_candidates)
        ),
        allow_sandbox_network=bool(
            stored.get("allow_sandbox_network", base.rewind_allow_sandbox_network)
        ),
        redact_secrets=bool(stored.get("redact_secrets", base.rewind_redact_secrets)),
        retention_days=int(stored.get("retention_days", base.rewind_retention_days)),
    )


@router.get("/health", response_model=SystemHealthResponse)
def get_health(db: Session = Depends(get_db)) -> SystemHealthResponse:
    eff = _effective_settings(db)
    docker_status = sandbox_engine.get_docker_status()
    groq_status = groq_client.get_status(
        eff.groq_default_model or None, eff.groq_fallback_model or None
    )
    git_ok = shutil.which("git") is not None
    return SystemHealthResponse(
        status="ok",
        version=__version__,
        python_version=sys.version.split()[0],
        git_available=git_ok,
        docker=docker_status,
        groq=groq_status,
        read_only_mode=(not docker_status.daemon_running or not docker_status.image_present),
    )


@router.get("/docker", response_model=DockerStatusResponse)
def get_docker_status() -> DockerStatusResponse:
    return sandbox_engine.get_docker_status()


@router.get("/groq", response_model=GroqStatusResponse)
def get_groq_status(db: Session = Depends(get_db)) -> GroqStatusResponse:
    eff = _effective_settings(db)
    return groq_client.get_status(
        eff.groq_default_model or None, eff.groq_fallback_model or None
    )


@router.get("/stats", response_model=OperationalStatsResponse)
def get_operational_stats(db: Session = Depends(get_db)) -> OperationalStatsResponse:
    projects_cnt = db.query(ProjectRecord).count()
    invs = db.query(InvestigationRecord).all()
    txs = db.query(RecoveryTransactionRecord).all()
    mem_cnt = db.query(RecoveryMemoryRecord).count()

    active_states = {
        WorkflowState.CREATED.value,
        WorkflowState.IMPORTING.value,
        WorkflowState.ANALYZING.value,
        WorkflowState.REPRODUCING.value,
        WorkflowState.COLLECTING_EVIDENCE.value,
        WorkflowState.INVESTIGATING.value,
        WorkflowState.PLANNING.value,
        WorkflowState.TESTING_CANDIDATES.value,
        WorkflowState.VERIFYING.value,
        WorkflowState.APPLYING.value,
        WorkflowState.POST_VERIFICATION.value,
    }

    verified = sum(1 for t in txs if t.status == "APPLIED")
    rolled_back = sum(1 for t in txs if t.status == "ROLLED_BACK")
    failed = sum(1 for i in invs if i.status == WorkflowState.FAILED.value) + sum(
        1 for t in txs if t.status == "POST_VERIFICATION_FAILED"
    )
    active = sum(1 for i in invs if i.status in active_states)

    durations: list[int] = []
    repro_durations: list[int] = []
    total_reqs = 0
    total_tokens = 0
    for inv in invs:
        m = InvestigationMetrics.model_validate_json(inv.metrics_json or "{}")
        if m.investigation_duration_ms > 0:
            durations.append(m.investigation_duration_ms)
        if m.reproduction_duration_ms > 0:
            repro_durations.append(m.reproduction_duration_ms)
        total_reqs += m.llm_requests
        total_tokens += m.llm_total_tokens

    return OperationalStatsResponse(
        total_projects=projects_cnt,
        total_investigations=len(invs),
        verified_recoveries=verified,
        failed_recoveries=failed,
        rolled_back_recoveries=rolled_back,
        active_investigations=active,
        avg_investigation_duration_ms=round(sum(durations) / len(durations), 1)
        if durations
        else 0.0,
        avg_reproduction_duration_ms=round(
            sum(repro_durations) / len(repro_durations), 1
        )
        if repro_durations
        else 0.0,
        total_llm_requests=total_reqs,
        total_llm_tokens=total_tokens,
        memory_entries_count=mem_cnt,
    )


@router.get("/settings", response_model=SettingsResponse)
def get_system_settings(db: Session = Depends(get_db)) -> SettingsResponse:
    return _effective_settings(db)


@router.put("/settings", response_model=SettingsResponse)
def update_system_settings(
    payload: SettingsUpdateRequest, db: Session = Depends(get_db)
) -> SettingsResponse:
    updates = payload.model_dump(exclude_none=True)
    for k, v in updates.items():
        rec = db.query(AppSettingRecord).filter(AppSettingRecord.key == k).first()
        if rec:
            rec.value_json = json.dumps(v)
        else:
            db.add(AppSettingRecord(key=k, value_json=json.dumps(v)))
    db.commit()
    return _effective_settings(db)
