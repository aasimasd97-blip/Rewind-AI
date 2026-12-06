"""Recovery transaction history and rollback endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.serializers import serialize_transaction
from app.database.models import ProjectRecord, RecoveryTransactionRecord
from app.database.session import get_db
from app.engines.rollback import RollbackEngine
from app.schemas.recovery import RollbackRequest, RollbackResponse, TransactionResponse


router = APIRouter(prefix="/api/transactions", tags=["recovery-transactions"])
rollback_engine = RollbackEngine()


@router.get("", response_model=list[TransactionResponse])
def list_transactions(db: Session = Depends(get_db)) -> list[TransactionResponse]:
    rows = (
        db.query(RecoveryTransactionRecord)
        .order_by(RecoveryTransactionRecord.created_at.desc())
        .all()
    )
    return [serialize_transaction(r) for r in rows]


@router.get("/{transaction_id}", response_model=TransactionResponse)
def get_transaction(
    transaction_id: str, db: Session = Depends(get_db)
) -> TransactionResponse:
    tx = (
        db.query(RecoveryTransactionRecord)
        .filter(RecoveryTransactionRecord.id == transaction_id)
        .first()
    )
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    return serialize_transaction(tx)


@router.post("/{transaction_id}/rollback", response_model=RollbackResponse)
def rollback_transaction(
    transaction_id: str,
    payload: RollbackRequest | None = None,
    db: Session = Depends(get_db),
) -> RollbackResponse:
    tx = (
        db.query(RecoveryTransactionRecord)
        .filter(RecoveryTransactionRecord.id == transaction_id)
        .first()
    )
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    project = db.query(ProjectRecord).filter(ProjectRecord.id == tx.project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Associated project not found.")

    reason = payload.reason if payload else "User requested rollback"
    res = rollback_engine.rollback_transaction(db, tx, project, reason=reason)
    if res.status == "ROLLBACK_CONFLICT":
        raise HTTPException(status_code=409, detail=res.message)
    return res
