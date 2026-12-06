"""Integration tests for full workflow, API endpoints, Docker policy, fixtures, and rollback."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.engines.project_intelligence import ProjectIntelligenceEngine
from app.engines.recovery import RecoveryApplicationEngine
from app.engines.rollback import RollbackEngine
from app.engines.sandbox import DockerSandboxBackend, SandboxExecutionEngine, SandboxExecutionResult
from app.orchestration.workflow import WorkflowOrchestrator
from app.schemas.common import VerificationStatus, WorkflowState
from app.schemas.recovery import RecoveryApprovalRequest
from app.schemas.system import DockerStatusResponse
from app.security.command_guard import validate_command


class TestIsolatedSubprocessBackend:
    """Test-only isolated subprocess runner used ONLY inside pytest when Docker daemon is unavailable."""

    def get_status(self) -> DockerStatusResponse:
        return DockerStatusResponse(
            available=True,
            daemon_running=True,
            image_present=True,
            image_name="test-isolated-runner",
            message="Test runner active",
        )

    def execute(
        self,
        workspace_dir: Path,
        command: str,
        timeout_seconds: int,
        allow_network: bool = False,
        approved_command: bool = False,
    ) -> SandboxExecutionResult:
        validation = validate_command(command, approved=approved_command)
        if validation.decision != "SAFE":
            return SandboxExecutionResult(
                status="blocked",
                exit_code=None,
                stdout="",
                stderr=validation.reason,
                duration_ms=0,
                isolation_mode="test_subprocess",
                blocked_reason=validation.reason,
            )

        argv = list(validation.argv)
        if argv[0] in {"python", "python3"}:
            argv[0] = sys.executable

        env = {
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", r"C:\Windows"),
            "TEMP": os.environ.get("TEMP", ""),
            "TMP": os.environ.get("TMP", ""),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        start = time.perf_counter()
        try:
            proc = subprocess.run(
                argv,
                cwd=str(workspace_dir),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            dur = int((time.perf_counter() - start) * 1000)
            return SandboxExecutionResult(
                status="completed" if proc.returncode == 0 else "failed",
                exit_code=proc.returncode,
                stdout=proc.stdout,
                stderr=proc.stderr,
                duration_ms=dur,
                isolation_mode="test_subprocess",
            )
        except subprocess.TimeoutExpired:
            return SandboxExecutionResult(
                status="timed_out",
                exit_code=None,
                stdout="",
                stderr="Timed out",
                duration_ms=timeout_seconds * 1000,
                timed_out=True,
                isolation_mode="test_subprocess",
            )


def test_docker_backend_hardening_options_and_unavailable_graceful(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Verify DockerSandboxBackend enforces hardened flags and reports BLOCKED cleanly when Docker is missing."""
    backend = DockerSandboxBackend()
    # Real check on host (no Docker installed here) must report unavailable & blocked, never run on host
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "app.py").write_text("print('should not run on host')", encoding="utf-8")
    blocked_res = backend.execute(ws, "python app.py", timeout_seconds=10)
    if not backend.get_status().daemon_running:
        assert blocked_res.status == "blocked"
        assert "should not run on host" not in blocked_res.stdout

    # Now mock Docker client to verify container security options passed to Docker SDK
    fake_container = MagicMock()
    fake_container.wait.return_value = {"StatusCode": 0}
    fake_container.logs.side_effect = [b"hello\n", b""]

    fake_client = MagicMock()
    fake_client.ping.return_value = True
    fake_client.images.get.return_value = MagicMock()
    fake_client.containers.create.return_value = fake_container

    monkeypatch.setattr(backend, "_get_client", lambda: fake_client)
    ok_res = backend.execute(ws, "python app.py", timeout_seconds=15, allow_network=False)
    assert ok_res.status == "completed"
    assert ok_res.exit_code == 0

    _, kwargs = fake_client.containers.create.call_args
    assert kwargs["network_disabled"] is True
    assert kwargs["privileged"] is False
    assert kwargs["user"] == "10001:10001"
    assert "ALL" in kwargs["cap_drop"]
    assert "no-new-privileges:true" in kwargs["security_opt"]
    assert "/var/run/docker.sock" not in str(kwargs["volumes"])
    fake_container.remove.assert_called_once_with(force=True)


@pytest.mark.parametrize(
    "fixture_name,failing_cmd",
    [
        ("02_incorrect_import", "python main.py"),
        ("03_syntax_error", "python calculator.py"),
        ("04_broken_config", "python service.py"),
        ("05_invalid_file_path", "python loader.py"),
        ("06_circular_import", "python module_a.py"),
        ("07_incorrect_entry_point", "python app.py"),
        ("08_dependency_conflict", "python models.py"),
        ("09_git_regression", "python -m pytest -q"),
    ],
)
def test_end_to_end_demo_fixture_recovery_and_rollback(
    isolated_env: Path, fixture_name: str, failing_cmd: str
):
    """End-to-end test: import -> reproduce -> evidence -> hypotheses -> candidates -> verify -> approve -> apply -> rollback."""
    src_fixture = (
        Path(__file__).resolve().parents[2] / "fixtures" / "demo_projects" / fixture_name
    )
    # Copy fixture to temp dir so we verify original copy integrity and rollback safely
    proj_copy = isolated_env / f"orig_{fixture_name}"
    shutil.copytree(src_fixture, proj_copy)

    intel_engine = ProjectIntelligenceEngine()
    pid, name, src, ws, snap_hash = intel_engine.import_local_directory(str(proj_copy))
    report = intel_engine.analyze_project(pid, name, ws, src)

    from app.database.models import CandidateRecord, InvestigationRecord, ProjectRecord
    from app.database.session import SessionLocal
    from app.utils.hashing import compute_project_snapshot_hashes

    db = SessionLocal()
    try:
        db.add(
            ProjectRecord(
                id=pid,
                name=name,
                source_type="local",
                source_path=str(src),
                workspace_path=str(ws),
                language=report.programming_language,
                framework=report.detected_framework,
                project_type=report.project_type,
                entry_point=report.entry_point,
                snapshot_hash=snap_hash,
                intelligence_json=report.model_dump_json(),
            )
        )
        inv = InvestigationRecord(
            id=f"inv-{fixture_name}",
            project_id=pid,
            status=WorkflowState.CREATED.value,
            failing_command=failing_cmd,
            checkpoint_stage=WorkflowState.ANALYZING.value,
        )
        db.add(inv)
        db.commit()

        # Run orchestrator synchronously with isolated test backend
        orch = WorkflowOrchestrator(
            sandbox=SandboxExecutionEngine(backend=TestIsolatedSubprocessBackend())
        )
        orch.run_investigation(inv.id)

        db.refresh(inv)
        assert inv.status == WorkflowState.AWAITING_APPROVAL.value, (
            f"status={inv.status} error={inv.error_message}"
        )

        # Original project MUST remain untouched before approval
        current_orig_hash, _ = compute_project_snapshot_hashes(proj_copy)
        assert current_orig_hash == snap_hash

        cands = (
            db.query(CandidateRecord)
            .filter(CandidateRecord.investigation_id == inv.id)
            .order_by(CandidateRecord.rank_position.asc())
            .all()
        )
        assert len(cands) >= 1
        top = cands[0]
        assert top.verification_status in {
            VerificationStatus.VERIFIED.value,
            VerificationStatus.PARTIALLY_VERIFIED.value,
        }, (
            f"Top candidate={top.title} status={top.verification_status} "
            f"report={top.verification_report_json} logs={top.execution_logs}"
        )
        assert top.unified_diff.strip() != ""

        # Apply approved recovery
        proj = db.query(ProjectRecord).filter(ProjectRecord.id == pid).first()
        tx = RecoveryApplicationEngine().apply_recovery(
            db,
            inv,
            proj,
            top,
            RecoveryApprovalRequest(
                candidate_id=top.id, approved=True, acknowledge_risks=True
            ),
        )
        assert tx.status == "APPLIED"
        after_apply_hash, _ = compute_project_snapshot_hashes(proj_copy)
        assert after_apply_hash != snap_hash

        # Verify patched project actually passes pytest now!
        test_run = subprocess.run(
            [sys.executable, "-m", "pytest", "-q"],
            cwd=str(proj_copy),
            capture_output=True,
            text=True,
            check=False,
        )
        assert test_run.returncode == 0, test_run.stdout + test_run.stderr

        # Rollback restores exact original snapshot hash
        rb = RollbackEngine().rollback_transaction(db, tx, proj)
        assert rb.status == "ROLLED_BACK"
        after_rb_hash, _ = compute_project_snapshot_hashes(proj_copy)
        assert after_rb_hash == snap_hash
    finally:
        db.close()


def test_api_endpoints_and_read_only_mode(isolated_env: Path):
    """Test REST API endpoints end-to-end with TestClient in real read-only mode (no Docker)."""
    from app.main import app

    src_fixture = (
        Path(__file__).resolve().parents[2]
        / "fixtures"
        / "demo_projects"
        / "03_syntax_error"
    )
    with TestClient(app) as client:
        h = client.get("/api/system/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"

        imp = client.post(
            "/api/projects/import/local",
            json={"directory_path": str(src_fixture), "name": "syntax-demo"},
        )
        assert imp.status_code == 201
        proj = imp.json()
        pid = proj["id"]
        assert proj["intelligence"]["syntax_errors"]

        # Read file tree & graph
        assert client.get(f"/api/projects/{pid}/tree").status_code == 200
        assert client.get(f"/api/projects/{pid}/graph").status_code == 200

        # Start investigation & poll until AWAITING_APPROVAL
        inv_resp = client.post(
            "/api/investigations",
            json={
                "project_id": pid,
                "failing_command": "python calculator.py",
                "constraints": {"timeout_seconds": 15, "max_candidates": 2},
            },
        )
        assert inv_resp.status_code == 201
        inv_id = inv_resp.json()["id"]

        final_inv = None
        for _ in range(120):
            r = client.get(f"/api/investigations/{inv_id}")
            final_inv = r.json()
            if final_inv["status"] in {"AWAITING_APPROVAL", "COMPLETED", "FAILED"}:
                break
            time.sleep(0.25)

        assert final_inv is not None
        assert final_inv["status"] == "AWAITING_APPROVAL"
        assert len(final_inv["evidence"]) >= 1
        assert len(final_inv["hypotheses"]) >= 1

        cands = client.get(f"/api/investigations/{inv_id}/candidates").json()
        assert len(cands) >= 1
        assert "def calculate_discount" in cands[0]["unified_diff"]

        stats = client.get("/api/system/stats")
        assert stats.status_code == 200
        assert stats.json()["total_projects"] >= 1


def test_secondary_regression_rejection_and_checkpoint_cancel(isolated_env: Path):
    """Verify secondary regression detection rejects broken candidate while passing clean fix, and test cancel/resume."""
    from app.engines.verification import DeterministicVerificationEngine
    from app.schemas.common import RecoveryActionType
    from app.schemas.investigation import InvestigationConstraints, ReproductionResult
    from app.schemas.recovery import TypedRecoveryAction

    src_fix = (
        Path(__file__).resolve().parents[2]
        / "fixtures"
        / "demo_projects"
        / "10_secondary_regression"
    )
    intel_engine = ProjectIntelligenceEngine()
    pid, name, src, ws, _ = intel_engine.import_local_directory(str(src_fix))
    intel = intel_engine.analyze_project(pid, name, ws, src)

    verifier = DeterministicVerificationEngine(
        sandbox=SandboxExecutionEngine(backend=TestIsolatedSubprocessBackend())
    )
    repro = ReproductionResult(reproduced=True, status="reproduced", command="python billing.py", exit_code=1)

    # Candidate A: fixes TypeError in billing.py by returning 0.0 -> breaks test_calculate_invoice (secondary regression!)
    # Candidate B: fixes str(tax_rate) -> tax_rate -> passes both command and pytest!
    candidates = [
        {
            "id": "cand-regresses",
            "title": "Naive return 0",
            "actions": [
                TypedRecoveryAction(
                    action_type=RecoveryActionType.REPAIR_SOURCE_DEFECT,
                    target_file="billing.py",
                    description="Naive stub",
                    search_text="return apply_tax(subtotal, str(tax_rate))",
                    replace_text="return 0.0",
                )
            ],
            "dependency_changes": [],
            "required_commands": [],
            "changed_files_count": 1,
            "changed_lines_count": 2,
        },
        {
            "id": "cand-clean",
            "title": "Pass float tax_rate",
            "actions": [
                TypedRecoveryAction(
                    action_type=RecoveryActionType.REPAIR_SOURCE_DEFECT,
                    target_file="billing.py",
                    description="Remove str() cast",
                    search_text="return apply_tax(subtotal, str(tax_rate))",
                    replace_text="return apply_tax(subtotal, tax_rate)",
                )
            ],
            "dependency_changes": [],
            "required_commands": [],
            "changed_files_count": 1,
            "changed_lines_count": 2,
        },
    ]

    ranked = verifier.execute_and_verify_candidates(
        snapshot_dir=ws,
        candidates=candidates,
        intelligence=intel,
        reproduction=repro,
        failing_command="python billing.py",
        constraints=InvestigationConstraints(timeout_seconds=15, max_parallel_candidates=2),
    )
    by_id = {c["id"]: c for c in ranked}
    assert by_id["cand-regresses"]["verification_report"].status == VerificationStatus.FAILED
    assert by_id["cand-regresses"]["verification_report"].regression_failures_count >= 1
    assert by_id["cand-clean"]["verification_report"].status == VerificationStatus.VERIFIED
    assert ranked[0]["id"] == "cand-clean"

    # Verify cancellation & checkpoint resume
    from app.database.models import InvestigationRecord, ProjectRecord
    from app.database.session import SessionLocal

    db = SessionLocal()
    try:
        db.add(
            ProjectRecord(
                id=pid,
                name=name,
                source_type="local",
                source_path=str(src),
                workspace_path=str(ws),
                snapshot_hash="x",
                intelligence_json=intel.model_dump_json(),
            )
        )
        inv = InvestigationRecord(
            id="inv-cancel-1",
            project_id=pid,
            status=WorkflowState.CREATED.value,
            failing_command="python billing.py",
            checkpoint_stage=WorkflowState.ANALYZING.value,
            cancel_requested=True,
        )
        db.add(inv)
        db.commit()

        orch = WorkflowOrchestrator(
            sandbox=SandboxExecutionEngine(backend=TestIsolatedSubprocessBackend())
        )
        orch.run_investigation("inv-cancel-1")
        db.refresh(inv)
        assert inv.status == WorkflowState.CANCELLED.value
    finally:
        db.close()


def test_groq_live_connectivity_if_configured():
    """Verify real Groq model discovery and structured completion when GROQ_API_KEY is available."""
    from app.llm.groq_client import GroqClientService
    from pydantic import BaseModel

    client = GroqClientService()
    if not client._get_api_key():
        pytest.skip("GROQ_API_KEY not configured in .env or environment")

    status = client.get_status()
    if not status.configured:
        pytest.skip(f"Groq unreachable from current network: {status.status_message}")

    class PingSchema(BaseModel):
        status: str
        ok: bool

    parsed, meta = client.complete_structured(
        system_prompt='Return JSON: {"status": "ok", "ok": true}',
        user_prompt="Ping",
        response_schema=PingSchema,
    )
    assert meta["used_llm"] is True
    assert parsed is not None
    assert parsed.ok is True
