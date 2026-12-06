"""Transaction-based Automatic & Manual Rollback System with conflict detection."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.database.models import (
    InvestigationRecord,
    ProjectRecord,
    RecoveryTransactionRecord,
)
from app.schemas.common import WorkflowState
from app.schemas.recovery import RollbackResponse
from app.security.path_guard import safe_resolve_within
from app.utils.hashing import compute_project_snapshot_hashes, sha256_file


class RollbackEngine:
    """Restores project files from transaction backups after verifying no conflicting user edits."""

    def rollback_transaction(
        self,
        db: Session,
        tx: RecoveryTransactionRecord,
        project: ProjectRecord,
        reason: str = "User requested rollback",
    ) -> RollbackResponse:
        if tx.status == "ROLLED_BACK":
            return RollbackResponse(
                transaction_id=tx.id,
                status="ROLLED_BACK",
                message="Transaction was already rolled back.",
            )

        target_root = Path(project.source_path).resolve()
        if not target_root.exists():
            target_root = Path(project.workspace_path).resolve()

        original_hashes: dict[str, str] = json.loads(
            tx.original_file_hashes_json or "{}"
        )
        modified_hashes: dict[str, str] = json.loads(
            tx.modified_file_hashes_json or "{}"
        )
        created_files: list[str] = json.loads(tx.created_files_json or "[]")
        backup_dir = Path(tx.backup_dir).resolve()

        # 1. Conflict check: verify affected files were not modified after recovery transaction
        conflicts: list[str] = []
        for rel_posix, expected_mod_hash in modified_hashes.items():
            target = safe_resolve_within(target_root, rel_posix)
            if not target.exists():
                conflicts.append(f"{rel_posix} (deleted after recovery)")
                continue
            current_hash = sha256_file(target)
            if current_hash != expected_mod_hash:
                conflicts.append(
                    f"{rel_posix} (modified externally after recovery transaction)"
                )

        if conflicts:
            tx.status = "ROLLBACK_CONFLICT"
            tx.rollback_reason = f"Conflict detected: {'; '.join(conflicts)}"
            db.commit()
            return RollbackResponse(
                transaction_id=tx.id,
                status="ROLLBACK_CONFLICT",
                conflicts=conflicts,
                message=(
                    "Rollback aborted to protect subsequent user changes. "
                    f"Conflicting files: {', '.join(conflicts)}"
                ),
            )

        # 2. Restore backed-up files and remove newly created files
        restored_files: list[str] = []
        removed_created: list[str] = []

        for rel_posix in original_hashes:
            bak_file = backup_dir / rel_posix
            dest_file = safe_resolve_within(target_root, rel_posix)
            if bak_file.exists():
                dest_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(bak_file, dest_file)
                restored_files.append(rel_posix)

        for rel_posix in created_files:
            dest_file = safe_resolve_within(target_root, rel_posix)
            if dest_file.exists():
                dest_file.unlink(missing_ok=True)
                removed_created.append(rel_posix)

        # Sync workspace copy as well if different from source_path
        ws_copy = Path(project.workspace_path).resolve()
        if ws_copy != target_root and ws_copy.exists():
            for rel_posix in restored_files:
                src_f = safe_resolve_within(target_root, rel_posix)
                dst_f = safe_resolve_within(ws_copy, rel_posix)
                if src_f.exists():
                    dst_f.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_f, dst_f)
            for rel_posix in removed_created:
                dst_f = safe_resolve_within(ws_copy, rel_posix)
                if dst_f.exists():
                    dst_f.unlink(missing_ok=True)

        new_hash, _ = compute_project_snapshot_hashes(target_root)
        project.snapshot_hash = new_hash

        tx.status = "ROLLED_BACK"
        tx.rollback_reason = reason
        tx.rolled_back_at = datetime.now(timezone.utc)

        inv = (
            db.query(InvestigationRecord)
            .filter(InvestigationRecord.id == tx.investigation_id)
            .first()
        )
        if inv:
            inv.status = WorkflowState.ROLLED_BACK.value

        db.commit()
        return RollbackResponse(
            transaction_id=tx.id,
            status="ROLLED_BACK",
            restored_files=restored_files,
            removed_created_files=removed_created,
            message=f"Successfully rolled back transaction {tx.id[:8]}.",
        )
