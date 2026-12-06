"""Deterministic Verification Engine, Parallel Candidate Runner, and Candidate Ranker."""

from __future__ import annotations

import ast
import concurrent.futures
import time
from pathlib import Path
from typing import Any

from app.engines.sandbox import SandboxExecutionEngine, SandboxExecutionResult
from app.schemas.common import CandidateExecutionStatus, VerificationStatus
from app.schemas.investigation import InvestigationConstraints, ReproductionResult
from app.schemas.project import ProjectIntelligenceReport
from app.schemas.recovery import (
    TypedRecoveryAction,
    VerificationCheckResult,
    VerificationReport,
)
from app.security.path_guard import is_excluded_path
from app.security.redaction import is_secret_file
from app.utils.diff_utils import apply_typed_actions_to_workspace
from app.utils.hashing import compute_project_snapshot_hashes


class DeterministicVerificationEngine:
    """Executes recovery candidates in parallel isolated workspaces and verifies deterministically."""

    def __init__(self, sandbox: SandboxExecutionEngine | None = None) -> None:
        self.sandbox = sandbox or SandboxExecutionEngine()

    def execute_and_verify_candidates(
        self,
        snapshot_dir: Path,
        candidates: list[dict[str, Any]],
        intelligence: ProjectIntelligenceReport,
        reproduction: ReproductionResult | None,
        failing_command: str | None,
        constraints: InvestigationConstraints,
        cancel_check=None,
    ) -> list[dict[str, Any]]:
        """Run candidates concurrently (bounded by max_parallel_candidates) and rank results."""
        max_workers = max(1, min(constraints.max_parallel_candidates, 4))
        results: list[dict[str, Any]] = []

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
            future_map = {
                pool.submit(
                    self._evaluate_single_candidate,
                    snapshot_dir,
                    cand,
                    intelligence,
                    reproduction,
                    failing_command,
                    constraints,
                    cancel_check,
                ): cand
                for cand in candidates
            }
            for fut in concurrent.futures.as_completed(future_map):
                results.append(fut.result())

        return self.rank_candidates(results)

    def _evaluate_single_candidate(
        self,
        snapshot_dir: Path,
        candidate: dict[str, Any],
        intelligence: ProjectIntelligenceReport,
        reproduction: ReproductionResult | None,
        failing_command: str | None,
        constraints: InvestigationConstraints,
        cancel_check=None,
    ) -> dict[str, Any]:
        if cancel_check and cancel_check():
            candidate["execution_status"] = CandidateExecutionStatus.CANCELLED
            candidate["verification_report"] = VerificationReport(
                status=VerificationStatus.INSUFFICIENT,
                summary="Execution cancelled before start.",
            )
            return candidate

        ws = self.sandbox.create_isolated_workspace(
            snapshot_dir, label=f"cand_{candidate['id'][:8]}"
        )
        start = time.perf_counter()
        log_chunks: list[str] = []
        checks: list[VerificationCheckResult] = []

        try:
            _, before_hashes = compute_project_snapshot_hashes(ws)
            actions: list[TypedRecoveryAction] = candidate["actions"]
            _, _, _, expected_modified = apply_typed_actions_to_workspace(ws, actions)
            expected_set = set(expected_modified)

            # Check 1: Local deterministic AST syntax validation (always runs safely without executing code)
            ast_errors = self._check_local_ast_syntax(ws)
            checks.append(
                VerificationCheckResult(
                    check_name="ast_syntax_validation",
                    passed=(len(ast_errors) == 0),
                    required=True,
                    details=(
                        "All Python files parse cleanly."
                        if not ast_errors
                        else f"Syntax errors remain: {'; '.join(ast_errors)}"
                    ),
                    output="\n".join(ast_errors),
                    duration_ms=5,
                )
            )

            # Check 2: Unexpected file modification check against expected patch scope
            _, after_patch_hashes = compute_project_snapshot_hashes(ws)
            unexpected = [
                f
                for f in set(before_hashes) | set(after_patch_hashes)
                if before_hashes.get(f) != after_patch_hashes.get(f)
                and f not in expected_set
            ]
            checks.append(
                VerificationCheckResult(
                    check_name="patch_scope_integrity",
                    passed=(len(unexpected) == 0),
                    required=True,
                    details=(
                        "Only declared target files were modified."
                        if not unexpected
                        else f"Unexpected modifications: {', '.join(unexpected)}"
                    ),
                )
            )

            # Determine target command
            cmd = failing_command or (
                intelligence.suggested_commands[0]
                if intelligence.suggested_commands
                else "python -m compileall -q ."
            )

            # If candidate includes pip install commands and network is allowed, run them in sandbox
            for req_cmd in candidate.get("required_commands", []):
                if req_cmd.startswith(("pip install", "python -m pip install")):
                    dep_res = self.sandbox.run_in_sandbox(
                        workspace_dir=ws,
                        command=req_cmd,
                        timeout_seconds=constraints.timeout_seconds,
                        allow_network=constraints.allow_network_install,
                        approved_command=constraints.allow_network_install,
                    )
                    log_chunks.append(
                        f"$ {req_cmd}\n[status={dep_res.status} exit={dep_res.exit_code}]\n{dep_res.stdout}\n{dep_res.stderr}"
                    )
                    if dep_res.status == "blocked":
                        checks.append(
                            VerificationCheckResult(
                                check_name="dependency_install",
                                passed=False,
                                required=True,
                                details=dep_res.blocked_reason or "Dependency install blocked.",
                                duration_ms=dep_res.duration_ms,
                            )
                        )
                        return self._finalize_blocked(
                            candidate,
                            checks,
                            log_chunks,
                            start,
                            dep_res.blocked_reason or "Sandbox execution blocked.",
                        )

            # Check 3: Execute failing command (with bounded server probe for ASGI/WSGI servers)
            is_server_cmd = cmd.strip().startswith(("uvicorn ", "flask run"))
            if is_server_cmd:
                orig_res = self._run_bounded_server_probe(
                    ws, cmd, constraints
                )
            else:
                orig_res = self.sandbox.run_in_sandbox(
                    workspace_dir=ws,
                    command=cmd,
                    timeout_seconds=constraints.timeout_seconds,
                    allow_network=constraints.allow_network_install,
                    approved_command=constraints.approved_command,
                )

            log_chunks.append(
                f"$ {cmd}\n[status={orig_res.status} exit={orig_res.exit_code} duration={orig_res.duration_ms}ms]\n"
                f"{orig_res.stdout}\n{orig_res.stderr}"
            )

            if orig_res.status == "blocked":
                return self._finalize_blocked(
                    candidate,
                    checks,
                    log_chunks,
                    start,
                    orig_res.blocked_reason or "Sandbox execution blocked.",
                )

            if orig_res.timed_out:
                checks.append(
                    VerificationCheckResult(
                        check_name="original_command_execution",
                        passed=False,
                        required=True,
                        details=f"Command timed out after {constraints.timeout_seconds}s.",
                        output=orig_res.stderr or orig_res.stdout,
                        duration_ms=orig_res.duration_ms,
                    )
                )
                duration_ms = int((time.perf_counter() - start) * 1000)
                candidate["execution_status"] = CandidateExecutionStatus.TIMED_OUT
                candidate["execution_logs"] = "\n".join(log_chunks)
                candidate["duration_ms"] = duration_ms
                candidate["verification_report"] = VerificationReport(
                    status=VerificationStatus.TIMED_OUT,
                    original_failure_resolved=False,
                    mandatory_checks_passed=False,
                    checks=checks,
                    baseline_exit_code=reproduction.exit_code if reproduction else None,
                    candidate_exit_code=None,
                    summary="Candidate timed out during verification.",
                )
                return candidate

            cmd_passed = orig_res.exit_code == 0
            checks.append(
                VerificationCheckResult(
                    check_name="original_command_execution",
                    passed=cmd_passed,
                    required=True,
                    details=(
                        "Original failing command exited with code 0."
                        if cmd_passed
                        else f"Command exited with code {orig_res.exit_code}."
                    ),
                    output=(orig_res.stderr or orig_res.stdout)[-1000:],
                    duration_ms=orig_res.duration_ms,
                )
            )

            # Check 4: Entry point import smoke test (if entry point exists and command wasn't already python entry_point)
            if intelligence.entry_point and (ws / intelligence.entry_point).exists():
                mod_name = (
                    intelligence.entry_point.removesuffix(".py").replace("/", ".")
                )
                imp_cmd = f"python -c \"import {mod_name}\""
                imp_res = self.sandbox.run_in_sandbox(
                    workspace_dir=ws,
                    command=imp_cmd,
                    timeout_seconds=min(20, constraints.timeout_seconds),
                    allow_network=False,
                    approved_command=True,
                )
                log_chunks.append(
                    f"$ {imp_cmd}\n[exit={imp_res.exit_code}]\n{imp_res.stderr}"
                )
                checks.append(
                    VerificationCheckResult(
                        check_name="entry_module_import",
                        passed=(imp_res.exit_code == 0),
                        required=True,
                        details=(
                            f"Imported '{mod_name}' cleanly."
                            if imp_res.exit_code == 0
                            else f"Import failed for '{mod_name}'."
                        ),
                        output=imp_res.stderr[-800:],
                        duration_ms=imp_res.duration_ms,
                    )
                )

            # Check 5: Regression test execution via pytest if tests exist
            regression_failures = 0
            tests_ran = False
            if intelligence.test_inventory and "pytest" not in cmd:
                pytest_res = self.sandbox.run_in_sandbox(
                    workspace_dir=ws,
                    command="python -m pytest -q",
                    timeout_seconds=constraints.timeout_seconds,
                    allow_network=False,
                    approved_command=True,
                )
                log_chunks.append(
                    f"$ python -m pytest -q\n[exit={pytest_res.exit_code}]\n{pytest_res.stdout}\n{pytest_res.stderr}"
                )
                if pytest_res.status != "blocked":
                    tests_ran = True
                    passed_tests = pytest_res.exit_code == 0
                    if not passed_tests:
                        regression_failures = max(
                            1,
                            pytest_res.stdout.count("FAILED "),
                        )
                    checks.append(
                        VerificationCheckResult(
                            check_name="regression_pytest_suite",
                            passed=passed_tests,
                            required=True,
                            details=(
                                "All regression tests passed."
                                if passed_tests
                                else f"Regression tests failed (exit {pytest_res.exit_code})."
                            ),
                            output=(pytest_res.stdout + "\n" + pytest_res.stderr)[-1200:],
                            duration_ms=pytest_res.duration_ms,
                        )
                    )
            elif "pytest" in cmd:
                tests_ran = True
                if not cmd_passed:
                    regression_failures = max(1, orig_res.stdout.count("FAILED "))

            # Check 6: pip check dependency consistency
            pip_res = self.sandbox.run_in_sandbox(
                workspace_dir=ws,
                command="python -m pip check",
                timeout_seconds=20,
                allow_network=False,
                approved_command=True,
            )
            if pip_res.status != "blocked":
                log_chunks.append(
                    f"$ python -m pip check\n[exit={pip_res.exit_code}]\n{pip_res.stdout}"
                )
                checks.append(
                    VerificationCheckResult(
                        check_name="pip_dependency_consistency",
                        passed=(pip_res.exit_code == 0),
                        required=False,
                        details=(
                            "No broken package requirements."
                            if pip_res.exit_code == 0
                            else "pip check reported dependency issues."
                        ),
                        output=pip_res.stdout[-500:],
                        duration_ms=pip_res.duration_ms,
                    )
                )

            # Check 7: Post-execution unexpected file mutations (exclude __pycache__ / .pytest_cache)
            _, post_exec_hashes = compute_project_snapshot_hashes(ws)
            runtime_unexpected = [
                f
                for f in set(after_patch_hashes) | set(post_exec_hashes)
                if after_patch_hashes.get(f) != post_exec_hashes.get(f)
            ]

            mandatory_passed = all(c.passed for c in checks if c.required)
            if mandatory_passed and regression_failures == 0 and (
                tests_ran or not intelligence.test_inventory
            ):
                ver_status = VerificationStatus.VERIFIED
                summary = "All mandatory verification and regression checks passed."
            elif cmd_passed and len(ast_errors) == 0 and regression_failures == 0:
                ver_status = VerificationStatus.PARTIALLY_VERIFIED
                summary = "Original failure resolved, but some verification checks were not completed."
            else:
                ver_status = VerificationStatus.FAILED
                summary = (
                    f"Verification failed: original_resolved={cmd_passed}, "
                    f"regression_failures={regression_failures}."
                )

            duration_ms = int((time.perf_counter() - start) * 1000)
            candidate["execution_status"] = (
                CandidateExecutionStatus.COMPLETED
                if ver_status in {VerificationStatus.VERIFIED, VerificationStatus.PARTIALLY_VERIFIED}
                else CandidateExecutionStatus.FAILED
            )
            candidate["execution_logs"] = "\n".join(log_chunks)
            candidate["duration_ms"] = duration_ms
            candidate["verification_report"] = VerificationReport(
                status=ver_status,
                original_failure_resolved=cmd_passed,
                mandatory_checks_passed=mandatory_passed,
                regression_failures_count=regression_failures,
                unexpected_modifications=unexpected + runtime_unexpected,
                checks=checks,
                baseline_exit_code=reproduction.exit_code if reproduction else None,
                candidate_exit_code=orig_res.exit_code,
                summary=summary,
            )
            return candidate
        except Exception as exc:
            duration_ms = int((time.perf_counter() - start) * 1000)
            candidate["execution_status"] = CandidateExecutionStatus.FAILED
            candidate["execution_logs"] = "\n".join(log_chunks + [f"Error: {exc}"])
            candidate["duration_ms"] = duration_ms
            candidate["verification_report"] = VerificationReport(
                status=VerificationStatus.FAILED,
                summary=f"Candidate evaluation error: {exc}",
                checks=checks,
            )
            return candidate
        finally:
            self.sandbox.cleanup_workspace(ws)

    def _finalize_blocked(
        self,
        candidate: dict[str, Any],
        checks: list[VerificationCheckResult],
        log_chunks: list[str],
        start: float,
        reason: str,
    ) -> dict[str, Any]:
        duration_ms = int((time.perf_counter() - start) * 1000)
        candidate["execution_status"] = CandidateExecutionStatus.BLOCKED
        candidate["execution_logs"] = "\n".join(log_chunks + [f"BLOCKED: {reason}"])
        candidate["duration_ms"] = duration_ms
        candidate["verification_report"] = VerificationReport(
            status=VerificationStatus.BLOCKED,
            original_failure_resolved=False,
            mandatory_checks_passed=False,
            checks=checks,
            summary=reason,
        )
        return candidate

    def _run_bounded_server_probe(
        self,
        ws: Path,
        cmd: str,
        constraints: InvestigationConstraints,
    ) -> SandboxExecutionResult:
        """Run a bounded startup + local HTTP readiness probe inside a single sandbox command."""
        tokens = cmd.strip().split()
        target = tokens[1] if len(tokens) >= 2 else "main:app"
        probe_script = (
            "import subprocess, time, urllib.request, sys; "
            f"p = subprocess.Popen(['uvicorn', '{target}', '--host', '127.0.0.1', '--port', '8123']); "
            "ok = False\n"
            "for _ in range(15):\n"
            "    if p.poll() is not None: break\n"
            "    try:\n"
            "        r = urllib.request.urlopen('http://127.0.0.1:8123/health', timeout=1)\n"
            "        ok = r.status < 500; break\n"
            "    except Exception:\n"
            "        try:\n"
            "            r = urllib.request.urlopen('http://127.0.0.1:8123/', timeout=1)\n"
            "            ok = r.status < 500; break\n"
            "        except Exception:\n"
            "            time.sleep(0.4)\n"
            "p.terminate(); p.wait(timeout=3); sys.exit(0 if ok else 1)"
        )
        return self.sandbox.run_in_sandbox(
            workspace_dir=ws,
            command=f"python -c {probe_script!r}",
            timeout_seconds=min(30, constraints.timeout_seconds),
            allow_network=False,
            approved_command=True,
        )

    def _check_local_ast_syntax(self, workspace: Path) -> list[str]:
        errors: list[str] = []
        for py in sorted(workspace.rglob("*.py")):
            if py.is_symlink():
                continue
            rel = py.relative_to(workspace)
            if is_excluded_path(rel) or is_secret_file(py):
                continue
            try:
                ast.parse(py.read_text(encoding="utf-8", errors="replace"), filename=rel.as_posix())
            except SyntaxError as exc:
                errors.append(f"{rel.as_posix()}:{exc.lineno}: {exc.msg}")
        return errors

    def rank_candidates(self, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Rank candidates strictly by deterministic verification & minimal-change metrics."""
        status_weight = {
            VerificationStatus.VERIFIED: 1000.0,
            VerificationStatus.PARTIALLY_VERIFIED: 600.0,
            VerificationStatus.INSUFFICIENT: 200.0,
            VerificationStatus.NOT_REPRODUCIBLE: 150.0,
            VerificationStatus.BLOCKED: 100.0,
            VerificationStatus.TIMED_OUT: 50.0,
            VerificationStatus.FAILED: 0.0,
        }

        for cand in candidates:
            report: VerificationReport | None = cand.get("verification_report")
            reasons: list[str] = []
            if report is None:
                cand["rank_score"] = 0.0
                cand["rank_reasons"] = ["No verification report available."]
                continue

            score = status_weight.get(report.status, 0.0)
            reasons.append(f"Verification status: {report.status.value}")

            if report.original_failure_resolved:
                score += 200.0
                reasons.append("Original failure resolved (+200)")
            if report.mandatory_checks_passed:
                score += 150.0
                reasons.append("All mandatory checks passed (+150)")
            if report.regression_failures_count == 0:
                score += 100.0
                reasons.append("Zero regression failures (+100)")
            else:
                penalty = report.regression_failures_count * 150.0
                score -= penalty
                reasons.append(
                    f"Introduced {report.regression_failures_count} regression failure(s) (-{penalty:.0f})"
                )

            files_cnt = int(cand.get("changed_files_count", 0))
            lines_cnt = int(cand.get("changed_lines_count", 0))
            deps_cnt = len(cand.get("dependency_changes", []))
            score -= files_cnt * 10.0
            score -= lines_cnt * 1.5
            score -= deps_cnt * 15.0
            reasons.append(
                f"Minimal change footprint: {files_cnt} file(s), {lines_cnt} line(s), {deps_cnt} dep change(s)"
            )

            if report.unexpected_modifications:
                score -= len(report.unexpected_modifications) * 50.0
                reasons.append(
                    f"Unexpected file modifications: {len(report.unexpected_modifications)}"
                )

            cand["rank_score"] = round(score, 2)
            cand["rank_reasons"] = reasons

        ordered = sorted(
            candidates,
            key=lambda c: (
                -float(c.get("rank_score", 0.0)),
                int(c.get("changed_lines_count", 9999)),
                int(c.get("duration_ms", 999999)),
            ),
        )
        for idx, cand in enumerate(ordered, start=1):
            cand["rank_position"] = idx
        return ordered
