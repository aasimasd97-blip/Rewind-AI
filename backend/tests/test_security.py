"""Security tests: path traversal, ZIP-slip, ZIP bomb, command policy, redaction, symlinks, rollback conflict."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest

from app.engines.project_intelligence import ProjectIntelligenceEngine
from app.engines.recovery import RecoveryApplicationEngine, RecoveryApplicationError
from app.engines.rollback import RollbackEngine
from app.schemas.recovery import RecoveryApprovalRequest, TypedRecoveryAction
from app.schemas.common import RecoveryActionType
from app.security.command_guard import validate_command, validate_recovery_action
from app.security.path_guard import SecurityViolationError, safe_extract_zip, safe_resolve_within, validate_git_url
from app.security.redaction import is_secret_file, redact_secrets


def test_path_traversal_rejected(tmp_path: Path):
    base = tmp_path / "proj"
    base.mkdir()
    with pytest.raises(SecurityViolationError):
        safe_resolve_within(base, "../outside.txt")
    with pytest.raises(SecurityViolationError):
        safe_resolve_within(base, "/etc/passwd")
    assert safe_resolve_within(base, "sub/file.py") == (base / "sub" / "file.py").resolve()


def test_zip_slip_rejected(tmp_path: Path):
    zip_path = tmp_path / "evil.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("../../evil.txt", "pwned")
    with pytest.raises(SecurityViolationError):
        safe_extract_zip(zip_path, tmp_path / "out")


def test_zip_bomb_size_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        "app.security.path_guard.load_execution_policy",
        lambda: {"max_zip_uncompressed_bytes": 100, "max_zip_files": 10},
    )
    zip_path = tmp_path / "big.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("big.txt", "A" * 500)
    with pytest.raises(SecurityViolationError):
        safe_extract_zip(zip_path, tmp_path / "out")


def test_command_guard_rejects_unsafe_commands():
    assert validate_command("python main.py && rm -rf /").decision == "REJECTED"
    assert validate_command("python main.py; cat /etc/passwd").decision == "REJECTED"
    assert validate_command("docker run -v /var/run/docker.sock:/var/run/docker.sock alpine").decision == "REJECTED"
    assert validate_command("python -m pip install requests").decision == "REQUIRES_APPROVAL"
    assert validate_command("python -m pip install requests", approved=True).decision == "SAFE"
    assert validate_command("python -m pytest").decision == "SAFE"


def test_secret_redaction_and_secret_file_protection(tmp_path: Path):
    raw = (
        "GROQ_API_KEY=gsk_1234567890abcdefghijklmnop\n"
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abcdefghijklmno.signaturesignature\n"
        "url = https://alice:SuperSecretPass@example.com/repo.git\n"
    )
    redacted = redact_secrets(raw)
    assert "gsk_1234567890abcdefghijklmnop" not in redacted
    assert "SuperSecretPass" not in redacted
    assert "eyJhbGciOiJIUzI1NiJ9" not in redacted

    assert is_secret_file(tmp_path / ".env") is True
    assert is_secret_file(tmp_path / "private.key") is True
    assert is_secret_file(tmp_path / ".env.example") is False

    # Refuses recovery action targeting .env or .git
    with pytest.raises(SecurityViolationError):
        validate_recovery_action(
            TypedRecoveryAction(
                action_type=RecoveryActionType.MODIFY_CONFIG_TEMPLATE,
                target_file=".env",
                description="bad",
                new_content="X=1",
            ),
            tmp_path,
        )
    with pytest.raises(SecurityViolationError):
        validate_recovery_action(
            TypedRecoveryAction(
                action_type=RecoveryActionType.REPAIR_SOURCE_DEFECT,
                target_file=".git/config",
                description="bad",
                new_content="x",
            ),
            tmp_path,
        )


def test_git_url_validation():
    assert validate_git_url("https://github.com/org/repo.git") == "https://github.com/org/repo.git"
    with pytest.raises(SecurityViolationError):
        validate_git_url("file:///C:/local/repo")
    with pytest.raises(SecurityViolationError):
        validate_git_url("https://user:token@github.com/org/repo.git")
    with pytest.raises(SecurityViolationError):
        validate_git_url("--upload-pack=evil")


def test_symlink_rejected_in_safe_resolve(tmp_path: Path):
    base = tmp_path / "proj"
    base.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    link = base / "escape.txt"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("Symlink creation requires developer mode / privilege on this Windows host")
    with pytest.raises(SecurityViolationError):
        safe_resolve_within(base, "escape.txt")


def test_unauthorized_approval_and_rollback_conflict(isolated_env: Path):
    from app.database.models import CandidateRecord, InvestigationRecord, ProjectRecord
    from app.database.session import SessionLocal
    from app.utils.hashing import compute_project_snapshot_hashes

    proj_dir = isolated_env / "sample_app"
    proj_dir.mkdir()
    target = proj_dir / "app.py"
    target.write_text("def greet():\n    return 'hi'\n", encoding="utf-8")

    intel_engine = ProjectIntelligenceEngine()
    pid, name, src, ws, snap_hash = intel_engine.import_local_directory(str(proj_dir))
    report = intel_engine.analyze_project(pid, name, ws, src)

    db = SessionLocal()
    try:
        proj = ProjectRecord(
            id=pid,
            name=name,
            source_type="local",
            source_path=str(src),
            workspace_path=str(ws),
            snapshot_hash=snap_hash,
            intelligence_json=report.model_dump_json(),
        )
        inv = InvestigationRecord(
            id="inv-sec-1",
            project_id=pid,
            status="AWAITING_APPROVAL",
            failing_command="python app.py",
        )
        cand = CandidateRecord(
            id="cand-sec-1",
            investigation_id="inv-sec-1",
            title="Update greeting",
            description="Change hi to hello",
            hypothesis_id="HYP-001",
            actions_json=json.dumps(
                [
                    {
                        "action_type": "repair_source_defect",
                        "target_file": "app.py",
                        "description": "Change greeting",
                        "search_text": "return 'hi'",
                        "replace_text": "return 'hello'",
                    }
                ]
            ),
        )
        db.add_all([proj, inv, cand])
        db.commit()

        rec_engine = RecoveryApplicationEngine()
        # 1. Unapproved application rejected
        with pytest.raises(PermissionError):
            rec_engine.apply_recovery(
                db,
                inv,
                proj,
                cand,
                RecoveryApprovalRequest(candidate_id="cand-sec-1", approved=False),
            )
        assert "return 'hi'" in target.read_text(encoding="utf-8")

        # 2. Approved application succeeds
        tx = rec_engine.apply_recovery(
            db,
            inv,
            proj,
            cand,
            RecoveryApprovalRequest(
                candidate_id="cand-sec-1", approved=True, acknowledge_risks=True
            ),
        )
        assert tx.status == "APPLIED"
        assert "return 'hello'" in target.read_text(encoding="utf-8")

        # 3. External edit creates rollback conflict and prevents overwriting user work
        target.write_text("def greet():\n    return 'user manual edit'\n", encoding="utf-8")
        rb = RollbackEngine().rollback_transaction(db, tx, proj)
        assert rb.status == "ROLLBACK_CONFLICT"
        assert "app.py" in rb.conflicts[0]
        assert "user manual edit" in target.read_text(encoding="utf-8")
    finally:
        db.close()
