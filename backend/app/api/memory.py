"""Recovery Memory browse, search, and deletion endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.serializers import serialize_memory
from app.database.session import get_db
from app.engines.recovery_memory import RecoveryMemoryEngine
from app.schemas.memory import RecoveryMemorySearchResponse


router = APIRouter(prefix="/api/memory", tags=["recovery-memory"])
memory_engine = RecoveryMemoryEngine()


@router.get("", response_model=RecoveryMemorySearchResponse)
def search_memory(
    q: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
) -> RecoveryMemorySearchResponse:
    rows = memory_engine.search_similar(db, query=q, limit=limit)
    items = [serialize_memory(r) for r in rows]
    return RecoveryMemorySearchResponse(items=items, total=len(items))


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory_entry(memory_id: str, db: Session = Depends(get_db)) -> None:
    deleted = memory_engine.delete_entry(db, memory_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory entry not found.")
