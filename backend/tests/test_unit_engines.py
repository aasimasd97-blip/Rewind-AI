"""Unit tests for deterministic engines, hashing, ranking, memory, and orchestration."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from app.engines.evidence_collection import EvidenceCollectionEngine
from app.engines.project_intelligence import ProjectIntelligenceEngine
from app.engines.recovery_memory import RecoveryMemoryEngine, normalize_error_signature
from app.engines.recovery_planner import RecoveryPlanningEngine
from app.engines.root_cause import RootCauseInvestigationEngine
from app.engines.verification import DeterministicVerificationEngine
from app.schemas.common import RecoveryActionType, VerificationStatus
from app.schemas.investigation import EvidenceItem, ReproductionResult
from app.schemas.recovery import TypedRecoveryAction, VerificationCheckResult, VerificationReport
from app.utils.diff_utils import apply_typed_actions_to_workspace
from app.utils.hashing import compute_project_snapshot_hashes


def test_project_scanning_exclusions_and_ast_graph(isolated_env: Path):
    proj = isolated_env / "my_proj"
    (proj / ".venv" / "lib").mkdir(parents=True)
    (proj / ".venv" / "lib" / "ignored.py").write_text("x = 1", encoding="utf-8")
    (proj / "__pycache__").mkdir()
    (proj / "__pycache__" / "a.pyc").write_bytes(b"1234")
    (proj / ".env").write_text("API_KEY=super_secret_value\n", encoding="utf-8")
    (proj / ".env.example").write_text("APP_PORT=8000\n", encoding="utf-8")
    (proj / "requirements.txt").write_text("fastapi==0.115.0\n", encoding="utf-8")
    (proj / "helper.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    (proj / "main.py").write_text(
        "from fastapi import FastAPI\nfrom helper import add\n\napp = FastAPI()\nif __name__ == '__main__':\n    print(add(1, 2))\n",
        encoding="utf-8",
    )
    (proj / "test_main.py").write_text("from helper import add\ndef test_add():\n    assert add(1, 2) == 3\n", encoding="utf-8")

    engine = ProjectIntelligenceEngine()
    pid, name, src, ws, snap_hash = engine.import_local_directory(str(proj))
    assert not (ws / ".venv").exists()
    assert not (ws / ".env").exists()
    assert (ws / ".env.example").exists()
    assert len(snap_hash) == 64

    report = engine.analyze_project(pid, name, ws, src)
    assert report.detected_framework == "FastAPI"
    assert report.entry_point == "main.py"
    assert report.python_file_count == 3
    assert "test_main.py" in report.test_inventory
    assert report.excluded_secrets_count >= 1
    assert any(d.name == "fastapi" for d in report.dependency_inventory)
    assert report.internal_dependency_graph is not None
    assert any(e.source == "main" and e.target == "helper" for e in report.internal_dependency_graph.edges)


def test_evidence_extraction_all_common_errors(isolated_env: Path):
    proj = isolated_env / "err_proj"
    proj.mkdir()
    (proj / "bad.py").write_text("def broken(\n", encoding="utf-8")
    (proj / "requirements.txt").write_text("pydantic==1.10.0\npydantic==2.9.0\n", encoding="utf-8")

    intel_engine = ProjectIntelligenceEngine()
    pid, name, src, ws, _ = intel_engine.import_local_directory(str(proj))
    intel = intel_engine.analyze_project(pid, name, ws, src)

    repro = ReproductionResult(
        reproduced=True,
        status="reproduced",
        command="python missing.py",
        exit_code=1,
        stderr=(
            'Traceback (most recent call last):\n'
            '  File "app.py", line 4, in <module>\n'
            "ModuleNotFoundError: No module named 'yaml'\n"
            "FileNotFoundError: [Errno 2] No such file or directory: 'data/confg.json'\n"
        ),
    )

    ev_engine = EvidenceCollectionEngine()
    items = ev_engine.collect(ws, intel, repro, failing_command="python missing.py")
    ev_ids = [e.evidence_id for e in items]
    assert ev_ids[0] == "EV-001"
    cats = {e.category for e in items}
    assert "syntax_analysis" in cats
    assert "dependency_conflict" in cats
    assert "missing_dependency_or_import" in cats
    assert "invalid_file_path" in cats
    assert "entry_point_error" in cats


def test_root_cause_and_candidate_planning_deterministic(isolated_env: Path):
    fixture_src = Path(__file__).resolve().parents[2] / "fixtures" / "demo_projects" / "02_incorrect_import"
    intel_engine = ProjectIntelligenceEngine()
    pid, name, src, ws, _ = intel_engine.import_local_directory(str(fixture_src))
    intel = intel_engine.analyze_project(pid, name, ws, src)

    repro = ReproductionResult(
        reproduced=True,
        status="reproduced",
        command="python main.py",
        exit_code=1,
        stderr=(
            'Traceback (most recent call last):\n'
            '  File "main.py", line 1, in <module>\n'
            "ImportError: cannot import name 'compute_totl' from 'pricing'\n"
        ),
    )
    ev = EvidenceCollectionEngine().collect(ws, intel, repro, failing_command="python main.py")
    hyps, _ = RootCauseInvestigationEngine().investigate(ws, intel, ev, repro)
    assert len(hyps) >= 1
    assert hyps[0].supporting_evidence_ids

    cands, _ = RecoveryPlanningEngine().plan_candidates(
        "inv-1", ws, intel, ev, hyps, failing_command="python main.py"
    )
    assert len(cands) >= 1
    assert "compute_total" in cands[0]["unified_diff"]


def test_deterministic_candidate_ranking(isolated_env: Path):
    verifier = DeterministicVerificationEngine()
    cands = [
        {
            "id": "c_fail",
            "changed_files_count": 1,
            "changed_lines_count": 1,
            "dependency_changes": [],
            "duration_ms": 10,
            "verification_report": VerificationReport(
                status=VerificationStatus.FAILED,
                original_failure_resolved=False,
                mandatory_checks_passed=False,
                regression_failures_count=1,
            ),
        },
        {
            "id": "c_big_verified",
            "changed_files_count": 3,
            "changed_lines_count": 20,
            "dependency_changes": ["add_dependency: foo"],
            "duration_ms": 50,
            "verification_report": VerificationReport(
                status=VerificationStatus.VERIFIED,
                original_failure_resolved=True,
                mandatory_checks_passed=True,
                regression_failures_count=0,
            ),
        },
        {
            "id": "c_minimal_verified",
            "changed_files_count": 1,
            "changed_lines_count": 2,
            "dependency_changes": [],
            "duration_ms": 20,
            "verification_report": VerificationReport(
                status=VerificationStatus.VERIFIED,
                original_failure_resolved=True,
                mandatory_checks_passed=True,
                regression_failures_count=0,
            ),
        },
    ]
    ranked = verifier.rank_candidates(cands)
    assert [c["id"] for c in ranked] == ["c_minimal_verified", "c_big_verified", "c_fail"]
    assert ranked[0]["rank_position"] == 1


def test_recovery_memory_fts_and_deletion(isolated_env: Path):
    from app.database.session import SessionLocal
    from app.schemas.project import ProjectIntelligenceReport

    mem_engine = RecoveryMemoryEngine()
    intel = ProjectIntelligenceReport(
        project_name="demo",
        project_type="python_application",
        detected_framework="Python Standard",
        programming_language="Python",
    )
    ev = [
        EvidenceItem(
            evidence_id="EV-001",
            source="main.py",
            line_number=1,
            observation="ImportError: cannot import name 'compute_totl' from 'pricing'",
            category="import_error",
            error_type="ImportError",
            timestamp="2026-12-05T00:00:00Z",
        )
    ]
    db = SessionLocal()
    try:
        rec = mem_engine.record_experience(
            db=db,
            intelligence=intel,
            evidence=ev,
            candidate={"title": "Fix typo compute_totl", "description": "Rename symbol", "actions": []},
            root_cause_summary="Misspelled import symbol compute_totl",
            outcome="SUCCESS",
            duration_ms=42,
        )
        sig1 = normalize_error_signature("ImportError", r"C:\Users\a\main.py line 10: cannot import name 'x'")
        sig2 = normalize_error_signature("ImportError", "/workspace/main.py line 99: cannot import name 'x'")
        assert sig1 == sig2

        matches = mem_engine.search_similar(db, evidence=ev, limit=5)
        assert len(matches) == 1
        assert matches[0].id == rec.id

        fts_matches = mem_engine.search_similar(db, query="compute_totl", limit=5)
        assert len(fts_matches) == 1

        assert mem_engine.delete_entry(db, rec.id) is True
        assert mem_engine.search_similar(db, query="compute_totl", limit=5) == []
    finally:
        db.close()
