"""Recovery Memory Engine: persistent SQLite + FTS5 knowledge store for past recoveries."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.models import RecoveryMemoryRecord
from app.schemas.investigation import EvidenceItem
from app.schemas.project import ProjectIntelligenceReport
from app.schemas.recovery import RecoveryCandidateResponse
from app.security.redaction import redact_secrets


def normalize_error_signature(error_type: str | None, observation: str) -> str:
    """Create a deterministic normalized fingerprint independent of local paths and line numbers."""
    clean = observation or ""
    clean = re.sub(r"[A-Za-z]:\\[^\s'\"]+", "<PATH>", clean)
    clean = re.sub(r"/[^\s'\"]+", "<PATH>", clean)
    clean = re.sub(r"\bline \d+\b", "line <N>", clean)
    clean = re.sub(r"0x[0-9a-fA-F]+", "<ADDR>", clean)
    clean = re.sub(r"\s+", " ", clean).strip().lower()
    raw = f"{(error_type or 'unknown').lower()}::{clean[:200]}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


class RecoveryMemoryEngine:
    """Stores and retrieves past failure investigations and recovery outcomes without embeddings."""

    def record_experience(
        self,
        db: Session,
        intelligence: ProjectIntelligenceReport,
        evidence: list[EvidenceItem],
        candidate: dict[str, Any] | RecoveryCandidateResponse,
        root_cause_summary: str,
        outcome: str,  # "SUCCESS" | "FAILED"
        duration_ms: int,
        investigation_id: str | None = None,
    ) -> RecoveryMemoryRecord:
        primary_ev = evidence[0] if evidence else None
        error_type = (primary_ev.error_type if primary_ev else None) or "RuntimeError"
        obs = primary_ev.observation if primary_ev else root_cause_summary
        signature = normalize_error_signature(error_type, obs)

        dep_versions = {
            d.name: d.specifier or "*"
            for d in intelligence.dependency_inventory[:30]
        }

        if isinstance(candidate, RecoveryCandidateResponse):
            strategy = {
                "title": candidate.title,
                "description": candidate.description,
                "actions": [a.model_dump(mode="json") for a in candidate.actions],
            }
            ver_results = (
                candidate.verification_report.model_dump(mode="json")
                if candidate.verification_report
                else {}
            )
        else:
            strategy = {
                "title": candidate.get("title", ""),
                "description": candidate.get("description", ""),
                "actions": [
                    a.model_dump(mode="json") if hasattr(a, "model_dump") else a
                    for a in candidate.get("actions", [])
                ],
            }
            vr = candidate.get("verification_report")
            ver_results = (
                vr.model_dump(mode="json")
                if hasattr(vr, "model_dump")
                else (vr or {})
            )

        ev_summary = "; ".join(ev.observation for ev in evidence[:3])
        mem = RecoveryMemoryRecord(
            id=str(uuid.uuid4()),
            error_signature=signature,
            error_type=error_type,
            project_type=intelligence.project_type,
            framework=intelligence.detected_framework,
            dependency_versions_json=json.dumps(dep_versions),
            root_cause_summary=redact_secrets(root_cause_summary),
            evidence_summary=redact_secrets(ev_summary),
            recovery_strategy_json=json.dumps(strategy),
            verification_results_json=json.dumps(ver_results),
            outcome=outcome,
            duration_ms=duration_ms,
            source_investigation_id=investigation_id,
        )
        db.add(mem)
        db.flush()

        # Sync into FTS5 virtual table
        db.execute(
            text(
                """
                INSERT INTO recovery_memory_fts (
                    memory_id, error_signature, error_type, project_type,
                    root_cause_summary, evidence_summary, strategy_text
                ) VALUES (
                    :memory_id, :error_signature, :error_type, :project_type,
                    :root_cause_summary, :evidence_summary, :strategy_text
                )
                """
            ),
            {
                "memory_id": mem.id,
                "error_signature": mem.error_signature,
                "error_type": mem.error_type,
                "project_type": mem.project_type,
                "root_cause_summary": mem.root_cause_summary,
                "evidence_summary": mem.evidence_summary,
                "strategy_text": f"{strategy.get('title', '')} {strategy.get('description', '')}",
            },
        )
        db.commit()
        db.refresh(mem)
        return mem

    def search_similar(
        self,
        db: Session,
        evidence: list[EvidenceItem] | None = None,
        query: str | None = None,
        limit: int = 10,
    ) -> list[RecoveryMemoryRecord]:
        # Investigation lookups must never substitute unrelated recent history.
        # A missing evidence argument is reserved for the manual memory browser.
        if evidence is not None and not any(ev.error_type for ev in evidence):
            return []
        allowed_types = {ev.error_type for ev in evidence or [] if ev.error_type}
        matched_ids: list[str] = []

        # 1. Exact deterministic signature match first
        if evidence:
            sigs = [
                normalize_error_signature(ev.error_type, ev.observation)
                for ev in evidence[:5]
            ]
            exact_rows = (
                db.query(RecoveryMemoryRecord)
                .filter(RecoveryMemoryRecord.error_signature.in_(sigs))
                .order_by(RecoveryMemoryRecord.created_at.desc())
                .limit(limit)
                .all()
            )
            for row in exact_rows:
                matched_ids.append(row.id)

        # 2. FTS5 keyword search
        search_terms: list[str] = []
        if query and query.strip():
            search_terms.extend(re.findall(r"[A-Za-z0-9_]{3,}", query))
        elif evidence:
            for ev in evidence[:3]:
                if ev.error_type:
                    search_terms.append(ev.error_type)
                search_terms.extend(
                    w
                    for w in re.findall(r"[A-Za-z0-9_]{4,}", ev.observation)
                    if w.lower() not in {"from", "line", "file", "with", "that", "this"}
                )

        if search_terms:
            fts_query = " OR ".join(dict.fromkeys(search_terms[:8]))
            try:
                rows = db.execute(
                    text(
                        """
                        SELECT memory_id FROM recovery_memory_fts
                        WHERE recovery_memory_fts MATCH :q
                        ORDER BY rank
                        LIMIT :lim
                        """
                    ),
                    {"q": fts_query, "lim": limit},
                ).fetchall()
                for (mid,) in rows:
                    if mid not in matched_ids:
                        matched_ids.append(mid)
            except Exception:
                pass

        if not matched_ids:
            if evidence is not None:
                return []
            if query and query.strip():
                like_q = f"%{query.strip()}%"
                return (
                    db.query(RecoveryMemoryRecord)
                    .filter(
                        (RecoveryMemoryRecord.root_cause_summary.ilike(like_q))
                        | (RecoveryMemoryRecord.error_type.ilike(like_q))
                        | (RecoveryMemoryRecord.evidence_summary.ilike(like_q))
                    )
                    .order_by(RecoveryMemoryRecord.created_at.desc())
                    .limit(limit)
                    .all()
                )
            return (
                db.query(RecoveryMemoryRecord)
                .order_by(RecoveryMemoryRecord.created_at.desc())
                .limit(limit)
                .all()
            )

        records = (
            db.query(RecoveryMemoryRecord)
            .filter(RecoveryMemoryRecord.id.in_(matched_ids))
            .all()
        )
        if evidence is not None:
            records = [r for r in records if r.error_type in allowed_types and r.outcome == "SUCCESS"]
        by_id = {r.id: r for r in records}
        return [by_id[mid] for mid in matched_ids if mid in by_id][:limit]

    def delete_entry(self, db: Session, memory_id: str) -> bool:
        rec = (
            db.query(RecoveryMemoryRecord)
            .filter(RecoveryMemoryRecord.id == memory_id)
            .first()
        )
        if not rec:
            return False
        db.execute(
            text("DELETE FROM recovery_memory_fts WHERE memory_id = :mid"),
            {"mid": memory_id},
        )
        db.delete(rec)
        db.commit()
        return True
