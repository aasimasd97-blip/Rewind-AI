"""Investigation lifecycle, SSE live updates, evidence, candidates, and approval endpoints."""

from __future__ import annotations

import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.api.serializers import (
    serialize_candidate,
    serialize_investigation,
    serialize_log,
    serialize_transaction,
)
from app.database.models import (
    CandidateRecord,
    InvestigationRecord,
    ProjectRecord,
    WorkflowLogRecord,
)
from app.database.session import get_db
from app.engines.recovery import RecoveryApplicationEngine, RecoveryApplicationError
from app.orchestration.workflow import WorkflowOrchestrator, event_bus
from app.schemas.common import VerificationStatus, WorkflowState
from app.schemas.investigation import (
    EvidenceItem,
    InvestigationCreateRequest,
    InvestigationMetrics,
    InvestigationResponse,
    RootCauseHypothesis,
    WorkflowLogEntry,
)
from app.schemas.recovery import (
    CandidateSelectionRequest,
    RecoveryApprovalRequest,
    RecoveryCandidateResponse,
    TransactionResponse,
)


router = APIRouter(prefix="/api/investigations", tags=["investigations"])
orchestrator = WorkflowOrchestrator()
recovery_engine = RecoveryApplicationEngine()


@router.post("", response_model=InvestigationResponse, status_code=status.HTTP_201_CREATED)
def create_investigation(
    payload: InvestigationCreateRequest, db: Session = Depends(get_db)
) -> InvestigationResponse:
    project = (
        db.query(ProjectRecord).filter(ProjectRecord.id == payload.project_id).first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    inv = InvestigationRecord(
        id=str(uuid.uuid4()),
        project_id=project.id,
        status=WorkflowState.CREATED.value,
        failing_command=payload.failing_command,
        error_traceback=payload.error_traceback,
        log_excerpt=payload.log_excerpt,
        problem_description=payload.problem_description,
        constraints_json=payload.constraints.model_dump_json(),
        metrics_json=InvestigationMetrics().model_dump_json(),
        checkpoint_stage=WorkflowState.ANALYZING.value,
    )
    db.add(inv)
    db.commit()
    db.refresh(inv)

    orchestrator.start_background(inv.id)
    return serialize_investigation(inv, project_name=project.name)


@router.get("", response_model=list[InvestigationResponse])
def list_investigations(db: Session = Depends(get_db)) -> list[InvestigationResponse]:
    rows = (
        db.query(InvestigationRecord)
        .order_by(InvestigationRecord.created_at.desc())
        .all()
    )
    return [serialize_investigation(r) for r in rows]


@router.get("/{investigation_id}", response_model=InvestigationResponse)
def get_investigation(
    investigation_id: str, db: Session = Depends(get_db)
) -> InvestigationResponse:
    rec = (
        db.query(InvestigationRecord)
        .filter(InvestigationRecord.id == investigation_id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    return serialize_investigation(rec)


@router.post("/{investigation_id}/cancel", response_model=InvestigationResponse)
def cancel_investigation(
    investigation_id: str, db: Session = Depends(get_db)
) -> InvestigationResponse:
    rec = (
        db.query(InvestigationRecord)
        .filter(InvestigationRecord.id == investigation_id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    rec.cancel_requested = True
    if rec.status in {
        WorkflowState.CREATED.value,
        WorkflowState.AWAITING_APPROVAL.value,
    }:
        rec.status = WorkflowState.CANCELLED.value
    db.commit()
    db.refresh(rec)
    return serialize_investigation(rec)


@router.post("/{investigation_id}/resume", response_model=InvestigationResponse)
def resume_investigation(
    investigation_id: str, db: Session = Depends(get_db)
) -> InvestigationResponse:
    rec = (
        db.query(InvestigationRecord)
        .filter(InvestigationRecord.id == investigation_id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    rec.cancel_requested = False
    rec.error_message = None
    if rec.status in {WorkflowState.FAILED.value, WorkflowState.CANCELLED.value}:
        rec.status = rec.checkpoint_stage or WorkflowState.ANALYZING.value
    elif rec.status == WorkflowState.AWAITING_APPROVAL.value:
        # Allow re-running candidate verification from testing stage (e.g. after Docker starts)
        rec.checkpoint_stage = WorkflowState.REPRODUCING.value
        rec.status = WorkflowState.REPRODUCING.value
    db.commit()
    orchestrator.start_background(rec.id)
    db.refresh(rec)
    return serialize_investigation(rec)


@router.get("/{investigation_id}/logs", response_model=list[WorkflowLogEntry])
def get_investigation_logs(
    investigation_id: str, db: Session = Depends(get_db)
) -> list[WorkflowLogEntry]:
    rows = (
        db.query(WorkflowLogRecord)
        .filter(WorkflowLogRecord.investigation_id == investigation_id)
        .order_by(WorkflowLogRecord.id.asc())
        .all()
    )
    return [serialize_log(r) for r in rows]


@router.get("/{investigation_id}/events")
async def stream_investigation_events(investigation_id: str):
    """Server-Sent Events stream for live workflow updates."""
    loop = asyncio.get_running_loop()
    queue = event_bus.subscribe(investigation_id, loop)

    async def event_generator():
        try:
            yield {
                "event": "connected",
                "data": json.dumps({"investigation_id": investigation_id}),
            }
            while True:
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield {"event": ev.get("type", "update"), "data": json.dumps(ev)}
                except asyncio.TimeoutError:
                    yield {"event": "ping", "data": "{}"}
        finally:
            event_bus.unsubscribe(investigation_id, queue)

    return EventSourceResponse(event_generator())


@router.get("/{investigation_id}/evidence", response_model=list[EvidenceItem])
def get_investigation_evidence(
    investigation_id: str, db: Session = Depends(get_db)
) -> list[EvidenceItem]:
    rec = (
        db.query(InvestigationRecord)
        .filter(InvestigationRecord.id == investigation_id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    return [
        EvidenceItem.model_validate(e)
        for e in json.loads(rec.evidence_json or "[]")
    ]


@router.get("/{investigation_id}/hypotheses", response_model=list[RootCauseHypothesis])
def get_investigation_hypotheses(
    investigation_id: str, db: Session = Depends(get_db)
) -> list[RootCauseHypothesis]:
    rec = (
        db.query(InvestigationRecord)
        .filter(InvestigationRecord.id == investigation_id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    return [
        RootCauseHypothesis.model_validate(h)
        for h in json.loads(rec.hypotheses_json or "[]")
    ]


@router.get("/{investigation_id}/candidates", response_model=list[RecoveryCandidateResponse])
def get_investigation_candidates(
    investigation_id: str, db: Session = Depends(get_db)
) -> list[RecoveryCandidateResponse]:
    rows = (
        db.query(CandidateRecord)
        .filter(CandidateRecord.investigation_id == investigation_id)
        .order_by(CandidateRecord.rank_position.asc())
        .all()
    )
    return [serialize_candidate(r) for r in rows]


@router.post("/{investigation_id}/candidates/select", response_model=InvestigationResponse)
def select_candidate(
    investigation_id: str,
    payload: CandidateSelectionRequest,
    db: Session = Depends(get_db),
) -> InvestigationResponse:
    inv = (
        db.query(InvestigationRecord)
        .filter(InvestigationRecord.id == investigation_id)
        .first()
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    cand = (
        db.query(CandidateRecord)
        .filter(
            CandidateRecord.id == payload.candidate_id,
            CandidateRecord.investigation_id == investigation_id,
        )
        .first()
    )
    if not cand:
        raise HTTPException(status_code=404, detail="Candidate not found.")
    inv.selected_candidate_id = cand.id
    db.commit()
    db.refresh(inv)
    return serialize_investigation(rec=inv)


@router.post("/{investigation_id}/approve", response_model=TransactionResponse)
def approve_and_apply_recovery(
    investigation_id: str,
    payload: RecoveryApprovalRequest,
    db: Session = Depends(get_db),
) -> TransactionResponse:
    inv = (
        db.query(InvestigationRecord)
        .filter(InvestigationRecord.id == investigation_id)
        .first()
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    if not payload.approved:
        raise HTTPException(
            status_code=403,
            detail="Recovery application rejected: explicit user approval is required.",
        )

    project = (
        db.query(ProjectRecord).filter(ProjectRecord.id == inv.project_id).first()
    )
    cand = (
        db.query(CandidateRecord)
        .filter(
            CandidateRecord.id == payload.candidate_id,
            CandidateRecord.investigation_id == investigation_id,
        )
        .first()
    )
    if not project or not cand:
        raise HTTPException(status_code=404, detail="Project or candidate not found.")

    if inv.status != WorkflowState.AWAITING_APPROVAL.value:
        raise HTTPException(status_code=409, detail="Investigation is not awaiting approval. Do not reapply an old recovery; start a fresh investigation if needed.")
    if cand.verification_status not in {VerificationStatus.VERIFIED.value, VerificationStatus.PARTIALLY_VERIFIED.value}:
        raise HTTPException(status_code=409, detail="Selected candidate has not passed verification.")
    try:
        tx = recovery_engine.apply_recovery(db, inv, project, cand, payload)
        return serialize_transaction(tx)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RecoveryApplicationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
