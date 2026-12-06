"""Pydantic schemas for recovery memory."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class RecoveryMemoryItem(BaseModel):
    id: str
    error_signature: str
    error_type: str
    project_type: str
    framework: str
    dependency_versions: dict[str, str] = Field(default_factory=dict)
    root_cause_summary: str
    evidence_summary: str
    recovery_strategy: dict[str, Any] = Field(default_factory=dict)
    verification_results: dict[str, Any] = Field(default_factory=dict)
    outcome: str
    duration_ms: int = 0
    source_investigation_id: str | None = None
    created_at: datetime


class RecoveryMemorySearchResponse(BaseModel):
    items: list[RecoveryMemoryItem] = Field(default_factory=list)
    total: int = 0
