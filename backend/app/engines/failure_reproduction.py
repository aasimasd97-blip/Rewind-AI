"""Failure Reproduction Engine: reproduces reported failures inside isolated sandboxes."""

from __future__ import annotations

import re
from pathlib import Path

from app.engines.sandbox import SandboxExecutionEngine
from app.schemas.investigation import InvestigationConstraints, ReproductionResult
from app.schemas.project import ProjectIntelligenceReport
from app.security.redaction import redact_secrets


_TRACEBACK_RE = re.compile(
    r"(Traceback \(most recent call last\):[\s\S]+?(?:\n[A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Warning)?:\s*.*|\Z))"
)


def extract_python_traceback(text: str) -> str | None:
    """Extract the last Python traceback block from combined output."""
    if not text:
        return None
    matches = _TRACEBACK_RE.findall(text)
    if matches:
        return matches[-1].strip()
    # Fallback: look for SyntaxError or pytest failure line
    for marker in ("SyntaxError:", "IndentationError:", "FAILED ", "ERROR "):
        if marker in text:
            return text.strip()[-2000:]
    return None


class FailureReproductionEngine:
    """Reproduces software failures inside isolated workspaces."""

    def __init__(self, sandbox: SandboxExecutionEngine | None = None) -> None:
        self.sandbox = sandbox or SandboxExecutionEngine()

    def select_command(
        self,
        requested_command: str | None,
        intelligence: ProjectIntelligenceReport,
    ) -> str | None:
        if requested_command and requested_command.strip():
            return requested_command.strip()
        if intelligence.suggested_commands:
            return intelligence.suggested_commands[0]
        return None

    def reproduce(
        self,
        snapshot_dir: Path,
        command: str | None,
        constraints: InvestigationConstraints,
        user_traceback: str | None = None,
    ) -> ReproductionResult:
        if not command:
            return ReproductionResult(
                reproduced=False,
                status="not_reproducible",
                command=None,
                traceback=redact_secrets(user_traceback) if user_traceback else None,
                blocked_reason="No failing command or entry point command provided.",
            )

        isolated_ws = self.sandbox.create_isolated_workspace(
            snapshot_dir, label="repro"
        )
        try:
            exec_res = self.sandbox.run_in_sandbox(
                workspace_dir=isolated_ws,
                command=command,
                timeout_seconds=constraints.timeout_seconds,
                allow_network=constraints.allow_network_install,
                approved_command=constraints.approved_command,
            )

            combined = "\n".join(p for p in (exec_res.stderr, exec_res.stdout) if p)
            tb = extract_python_traceback(combined)

            if exec_res.status == "blocked":
                return ReproductionResult(
                    reproduced=False,
                    status="blocked",
                    command=command,
                    exit_code=exec_res.exit_code,
                    stdout=exec_res.stdout,
                    stderr=exec_res.stderr,
                    traceback=redact_secrets(user_traceback)
                    if user_traceback
                    else tb,
                    duration_ms=exec_res.duration_ms,
                    timed_out=False,
                    isolation_mode=exec_res.isolation_mode,
                    blocked_reason=exec_res.blocked_reason,
                    runtime_metadata=exec_res.runtime_metadata,
                )

            if exec_res.timed_out:
                return ReproductionResult(
                    reproduced=True,
                    status="timed_out",
                    command=command,
                    exit_code=exec_res.exit_code,
                    stdout=exec_res.stdout,
                    stderr=exec_res.stderr,
                    traceback=tb or "Execution timed out.",
                    duration_ms=exec_res.duration_ms,
                    timed_out=True,
                    isolation_mode=exec_res.isolation_mode,
                    runtime_metadata=exec_res.runtime_metadata,
                )

            failed = exec_res.exit_code is not None and exec_res.exit_code != 0
            return ReproductionResult(
                reproduced=failed,
                status="reproduced" if failed else "not_reproducible",
                command=command,
                exit_code=exec_res.exit_code,
                stdout=exec_res.stdout,
                stderr=exec_res.stderr,
                traceback=tb or (redact_secrets(user_traceback) if failed and user_traceback else None),
                duration_ms=exec_res.duration_ms,
                timed_out=False,
                isolation_mode=exec_res.isolation_mode,
                runtime_metadata=exec_res.runtime_metadata,
            )
        finally:
            self.sandbox.cleanup_workspace(isolated_ws)
