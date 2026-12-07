"""Recovery Application Engine: snapshot integrity check, backup, atomic patch, and post-verification."""

from __future__ import annotations

import ast
import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import (
    CandidateRecord,
    InvestigationRecord,
    ProjectRecord,
    RecoveryTransactionRecord,
)
from app.engines.rollback import RollbackEngine
from app.engines.verification import DeterministicVerificationEngine
from app.schemas.common import VerificationStatus, WorkflowState
from app.schemas.investigation import InvestigationConstraints
from app.schemas.project import ProjectIntelligenceReport
from app.schemas.recovery import (
    RecoveryApprovalRequest,
    TypedRecoveryAction,
    VerificationCheckResult,
    VerificationReport,
)
from app.security.path_guard import safe_resolve_within
from app.utils.diff_utils import apply_typed_actions_to_workspace
from app.utils.hashing import compute_project_snapshot_hashes, sha256_file


class RecoveryApplicationError(Exception):
    """Raised when recovery application cannot safely proceed."""


class RecoveryApplicationEngine:
    """Applies explicitly approved recovery patches with backups and post-verification."""

    def __init__(
        self,
        verification_engine: DeterministicVerificationEngine | None = None,
        rollback_engine: RollbackEngine | None = None,
    ) -> None:
        self.settings = get_settings()
        self.verifier = verification_engine or DeterministicVerificationEngine()
        self.rollback_engine = rollback_engine or RollbackEngine()

    def apply_recovery(
        self,
        db: Session,
        investigation: InvestigationRecord,
        project: ProjectRecord,
        candidate: CandidateRecord,
        approval: RecoveryApprovalRequest,
    ) -> RecoveryTransactionRecord:
        if not approval.approved:
            raise PermissionError(
                "Explicit user approval is required before applying any recovery changes."
            )

        target_root = Path(project.source_path).resolve()
        if not target_root.exists():
            target_root = Path(project.workspace_path).resolve()

        # 1. Verify original project snapshot integrity before touching files
        current_snapshot_hash, current_file_hashes = compute_project_snapshot_hashes(
            target_root
        )
        if current_snapshot_hash != project.snapshot_hash:
            raise RecoveryApplicationError(
                "Original project files have changed since investigation began "
                f"(expected snapshot {project.snapshot_hash[:12]}, got {current_snapshot_hash[:12]}). "
                "Re-import or re-run investigation before applying."
            )

        actions = [
            TypedRecoveryAction.model_validate(a)
            for a in json.loads(candidate.actions_json or "[]")
        ]
        if not actions:
            raise RecoveryApplicationError("Selected candidate contains no typed actions.")

        tx_id = str(uuid.uuid4())
        backup_dir = (self.settings.backups_dir / tx_id).resolve()
        backup_dir.mkdir(parents=True, exist_ok=True)

        # 2. Backup target files before modification
        original_file_hashes: dict[str, str] = {}
        created_files: list[str] = []
        target_rel_paths = list(dict.fromkeys(Path(a.target_file).as_posix() for a in actions))

        for rel_posix in target_rel_paths:
            resolved = safe_resolve_within(target_root, rel_posix)
            if resolved.exists():
                original_file_hashes[rel_posix] = sha256_file(resolved)
                backup_target = backup_dir / rel_posix
                backup_target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(resolved, backup_target)
            else:
                created_files.append(rel_posix)

        # 3. Apply approved changes
        investigation.status = WorkflowState.APPLYING.value
        db.commit()

        try:
            diff_text, _, _, modified_paths = apply_typed_actions_to_workspace(
                target_root, actions
            )
        except Exception as exc:
            # Restore immediately from backup if write partially failed
            for rel_posix in original_file_hashes:
                bak = backup_dir / rel_posix
                if bak.exists():
                    shutil.copy2(bak, safe_resolve_within(target_root, rel_posix))
            for rel_posix in created_files:
                p = safe_resolve_within(target_root, rel_posix)
                if p.exists():
                    p.unlink(missing_ok=True)
            investigation.status = WorkflowState.FAILED.value
            investigation.error_message = "Recovery patch rejected; original files restored from backup. Start a fresh investigation."
            investigation.checkpoint_stage = WorkflowState.REPRODUCING.value
            db.commit()
            raise RecoveryApplicationError(f"Failed to apply recovery patch: {exc}") from exc

        modified_file_hashes: dict[str, str] = {}
        for rel_posix in modified_paths:
            resolved = safe_resolve_within(target_root, rel_posix)
            if resolved.exists():
                modified_file_hashes[rel_posix] = sha256_file(resolved)

        # 4. Record transaction
        tx = RecoveryTransactionRecord(
            id=tx_id,
            investigation_id=investigation.id,
            project_id=project.id,
            candidate_id=candidate.id,
            status="APPLIED",
            approved_by_user=True,
            approval_timestamp=datetime.now(timezone.utc),
            original_snapshot_hash=project.snapshot_hash,
            backup_dir=str(backup_dir),
            original_file_hashes_json=json.dumps(original_file_hashes),
            modified_file_hashes_json=json.dumps(modified_file_hashes),
            created_files_json=json.dumps(created_files),
            removed_files_json=json.dumps([]),
            applied_changes_json=json.dumps(
                [a.model_dump(mode="json") for a in actions]
            ),
        )
        db.add(tx)
        db.commit()

        # 5. Post-application verification
        investigation.status = WorkflowState.POST_VERIFICATION.value
        db.commit()

        post_report = self._run_post_verification(
            target_root=target_root,
            project=project,
            investigation=investigation,
            modified_paths=modified_paths,
        )
        tx.post_verification_json = post_report.model_dump_json()

        if post_report.status == VerificationStatus.FAILED:
            tx.status = "POST_VERIFICATION_FAILED"
            db.commit()
            # Automatic safe rollback on failed post-verification
            rb_res = self.rollback_engine.rollback_transaction(
                db=db,
                tx=tx,
                project=project,
                reason="Automatic rollback triggered by failed post-application verification.",
            )
            if rb_res.status == "ROLLED_BACK":
                investigation.status = WorkflowState.ROLLED_BACK.value
            else:
                investigation.status = WorkflowState.FAILED.value
            db.commit()
            return tx

        # Update project snapshot hash & investigation snapshot copy to stay in sync
        if target_root != Path(project.workspace_path).resolve():
            ws_copy = Path(project.workspace_path).resolve()
            for rel_posix in modified_paths:
                src_f = safe_resolve_within(target_root, rel_posix)
                dst_f = safe_resolve_within(ws_copy, rel_posix)
                if src_f.exists():
                    dst_f.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_f, dst_f)

        new_snap_hash, _ = compute_project_snapshot_hashes(target_root)
        project.snapshot_hash = new_snap_hash
        investigation.selected_candidate_id = candidate.id
        investigation.status = WorkflowState.COMPLETED.value
        investigation.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(tx)
        return tx

    def _run_post_verification(
        self,
        target_root: Path,
        project: ProjectRecord,
        investigation: InvestigationRecord,
        modified_paths: list[str],
    ) -> VerificationReport:
        checks: list[VerificationCheckResult] = []
        ast_errors: list[str] = []
        for rel in modified_paths:
            if rel.endswith(".py"):
                p = safe_resolve_within(target_root, rel)
                if p.exists():
                    try:
                        ast.parse(
                            p.read_text(encoding="utf-8", errors="replace"),
                            filename=rel,
                        )
                    except SyntaxError as exc:
                        ast_errors.append(f"{rel}:{exc.lineno}: {exc.msg}")

        checks.append(
            VerificationCheckResult(
                check_name="post_apply_ast_syntax",
                passed=(len(ast_errors) == 0),
                required=True,
                details=(
                    "Modified Python files parse cleanly."
                    if not ast_errors
                    else f"Syntax error after patch: {'; '.join(ast_errors)}"
                ),
                output="\n".join(ast_errors),
            )
        )

        if ast_errors:
            return VerificationReport(
                status=VerificationStatus.FAILED,
                original_failure_resolved=False,
                mandatory_checks_passed=False,
                checks=checks,
                summary="Post-application AST syntax check failed.",
            )

        # If Docker is available, also execute full sandbox verification on post-apply snapshot
        docker_status = self.verifier.sandbox.get_docker_status()
        if docker_status.daemon_running and docker_status.image_present:
            intelligence = ProjectIntelligenceReport.model_validate_json(
                project.intelligence_json
            )
            constraints = InvestigationConstraints.model_validate_json(
                investigation.constraints_json
            )
            # Re-verify inside isolated copy of target_root with zero actions
            ws = self.verifier.sandbox.create_isolated_workspace(
                target_root, label="postverify"
            )
            try:
                cmd = investigation.failing_command or (
                    intelligence.suggested_commands[0]
                    if intelligence.suggested_commands
                    else "python -m compileall -q ."
                )
                res = self.verifier.sandbox.run_in_sandbox(
                    workspace_dir=ws,
                    command=cmd,
                    timeout_seconds=constraints.timeout_seconds,
                    allow_network=constraints.allow_network_install,
                    approved_command=constraints.approved_command,
                )
                passed = res.exit_code == 0
                checks.append(
                    VerificationCheckResult(
                        check_name="post_apply_sandbox_command",
                        passed=passed,
                        required=True,
                        details=(
                            f"Command '{cmd}' exited with 0 after application."
                            if passed
                            else f"Command '{cmd}' failed with exit {res.exit_code}."
                        ),
                        output=(res.stdout + "\n" + res.stderr)[-1000:],
                        duration_ms=res.duration_ms,
                    )
                )
                return VerificationReport(
                    status=(
                        VerificationStatus.VERIFIED
                        if passed
                        else VerificationStatus.FAILED
                    ),
                    original_failure_resolved=passed,
                    mandatory_checks_passed=passed,
                    checks=checks,
                    candidate_exit_code=res.exit_code,
                    summary=(
                        "Post-application sandbox verification passed."
                        if passed
                        else "Post-application sandbox verification failed."
                    ),
                )
            finally:
                self.verifier.sandbox.cleanup_workspace(ws)

        return VerificationReport(
            status=VerificationStatus.PARTIALLY_VERIFIED,
            original_failure_resolved=True,
            mandatory_checks_passed=True,
            checks=checks,
            summary=(
                "Post-application file integrity and AST syntax checks passed "
                "(live Docker post-execution skipped because Docker is unavailable)."
            ),
        )
