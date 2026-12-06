"""Isolated Sandbox Execution Engine using Docker containers."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import docker
from docker.errors import DockerException, ImageNotFound

from app.config import get_settings, load_execution_policy
from app.schemas.system import DockerStatusResponse
from app.security.command_guard import validate_command
from app.security.path_guard import is_excluded_path
from app.security.redaction import is_secret_file, redact_secrets


@dataclass
class SandboxExecutionResult:
    status: str  # "completed" | "failed" | "timed_out" | "blocked" | "cancelled"
    exit_code: int | None
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool = False
    isolation_mode: str = "docker"
    blocked_reason: str | None = None
    runtime_metadata: dict[str, Any] = field(default_factory=dict)


class SandboxBackend(Protocol):
    """Execution backend interface for isolated sandbox execution."""

    def get_status(self) -> DockerStatusResponse: ...

    def execute(
        self,
        workspace_dir: Path,
        command: str,
        timeout_seconds: int,
        allow_network: bool = False,
        approved_command: bool = False,
    ) -> SandboxExecutionResult: ...


class DockerSandboxBackend:
    """Production Docker container sandbox backend."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.policy = load_execution_policy()

    def _get_client(self) -> docker.DockerClient:
        return docker.from_env(timeout=5)

    def try_start_docker_desktop_bounded(self, max_wait_seconds: int = 8) -> DockerStatusResponse:
        """If Docker Desktop is installed on Windows but stopped, start it safely with bounded wait."""
        current = self.get_status()
        if current.daemon_running or os.name != "nt":
            return current

        desktop_exe = Path(r"C:\Program Files\Docker\Docker\Docker Desktop.exe")
        if not desktop_exe.exists():
            return current

        try:
            subprocess.Popen(
                [str(desktop_exe)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "DETACHED_PROCESS", 0)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
            )
        except Exception:
            return current

        deadline = time.monotonic() + max(1, min(max_wait_seconds, 15))
        while time.monotonic() < deadline:
            time.sleep(1.0)
            st = self.get_status()
            if st.daemon_running:
                return st
        return self.get_status()

    def get_status(self) -> DockerStatusResponse:
        image_name = self.settings.rewind_docker_image
        guide = [
            "1. Install Docker Desktop for Windows from https://www.docker.com/products/docker-desktop/",
            "2. Ensure WSL 2 or Hyper-V backend is enabled and start Docker Desktop.",
            "3. Build the Rewind AI sandbox image: docker build -t rewind-ai-sandbox:latest -f sandbox/Dockerfile .",
            "4. Run 'python scripts/doctor.py' to verify Docker readiness.",
        ]
        try:
            client = self._get_client()
            client.ping()
            image_present = True
            try:
                client.images.get(image_name)
            except ImageNotFound:
                image_present = False
            msg = (
                "Docker daemon running and sandbox image ready."
                if image_present
                else f"Docker daemon running, but sandbox image '{image_name}' is not built yet."
            )
            return DockerStatusResponse(
                available=True,
                daemon_running=True,
                image_present=image_present,
                image_name=image_name,
                message=msg,
                setup_guide=guide if not image_present else [],
            )
        except DockerException as exc:
            return DockerStatusResponse(
                available=False,
                daemon_running=False,
                image_present=False,
                image_name=image_name,
                message=(
                    f"Docker daemon unavailable ({type(exc).__name__}). "
                    "Read-only investigation mode is active; untrusted code execution is disabled."
                ),
                setup_guide=guide,
            )
        except Exception as exc:
            return DockerStatusResponse(
                available=False,
                daemon_running=False,
                image_present=False,
                image_name=image_name,
                message=f"Docker check error: {exc}",
                setup_guide=guide,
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
        if validation.decision == "REJECTED":
            return SandboxExecutionResult(
                status="blocked",
                exit_code=None,
                stdout="",
                stderr=validation.reason,
                duration_ms=0,
                isolation_mode="docker",
                blocked_reason=validation.reason,
            )
        if validation.decision == "REQUIRES_APPROVAL":
            return SandboxExecutionResult(
                status="blocked",
                exit_code=None,
                stdout="",
                stderr=validation.reason,
                duration_ms=0,
                isolation_mode="docker",
                blocked_reason=validation.reason,
            )

        status = self.get_status()
        if not status.daemon_running:
            return SandboxExecutionResult(
                status="blocked",
                exit_code=None,
                stdout="",
                stderr="",
                duration_ms=0,
                isolation_mode="docker",
                blocked_reason=status.message,
            )
        if not status.image_present:
            return SandboxExecutionResult(
                status="blocked",
                exit_code=None,
                stdout="",
                stderr="",
                duration_ms=0,
                isolation_mode="docker",
                blocked_reason=(
                    f"Sandbox image '{status.image_name}' not found. "
                    "Build with: docker build -t rewind-ai-sandbox:latest -f sandbox/Dockerfile ."
                ),
            )

        defaults = self.policy.get("container_defaults", {})
        max_bytes = int(
            defaults.get("max_output_bytes", self.settings.rewind_sandbox_max_output_bytes)
        )
        mem_limit = str(
            defaults.get("memory_limit", self.settings.rewind_sandbox_memory_limit)
        )
        cpu_quota = int(defaults.get("cpu_quota", self.settings.rewind_sandbox_cpu_quota))
        pids_limit = int(defaults.get("pids_limit", 128))
        user_spec = str(defaults.get("user", "10001:10001"))

        client = self._get_client()
        container = None
        start = time.perf_counter()
        timed_out = False

        try:
            container = client.containers.create(
                image=status.image_name,
                command=validation.argv,
                working_dir="/workspace",
                user=user_spec,
                network_disabled=(not allow_network),
                privileged=False,
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                mem_limit=mem_limit,
                cpu_quota=cpu_quota,
                pids_limit=pids_limit,
                environment={
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "PYTHONUNBUFFERED": "1",
                },
                volumes={
                    str(workspace_dir.resolve()): {
                        "bind": "/workspace",
                        "mode": "rw",
                    }
                },
            )
            container.start()
            try:
                wait_res = container.wait(timeout=timeout_seconds)
                exit_code = int(wait_res.get("StatusCode", -1))
            except Exception:
                timed_out = True
                exit_code = None
                try:
                    container.kill()
                except Exception:
                    pass

            raw_stdout = container.logs(stdout=True, stderr=False) or b""
            raw_stderr = container.logs(stdout=False, stderr=True) or b""
            stdout = redact_secrets(
                raw_stdout[:max_bytes].decode("utf-8", errors="replace")
            )
            stderr = redact_secrets(
                raw_stderr[:max_bytes].decode("utf-8", errors="replace")
            )
            duration_ms = int((time.perf_counter() - start) * 1000)

            return SandboxExecutionResult(
                status="timed_out"
                if timed_out
                else ("completed" if exit_code == 0 else "failed"),
                exit_code=exit_code,
                stdout=stdout,
                stderr=stderr,
                duration_ms=duration_ms,
                timed_out=timed_out,
                isolation_mode="docker",
                runtime_metadata={
                    "image": status.image_name,
                    "memory_limit": mem_limit,
                    "cpu_quota": cpu_quota,
                    "network_disabled": not allow_network,
                    "non_root_user": user_spec,
                },
            )
        finally:
            if container is not None:
                try:
                    container.remove(force=True)
                except Exception:
                    pass


class SandboxExecutionEngine:
    """Manages isolated temporary workspaces and delegates container execution."""

    def __init__(self, backend: SandboxBackend | None = None) -> None:
        self.settings = get_settings()
        self.backend: SandboxBackend = backend or DockerSandboxBackend()

    def get_docker_status(self) -> DockerStatusResponse:
        return self.backend.get_status()

    def create_isolated_workspace(
        self, source_snapshot_dir: Path, label: str = "exec"
    ) -> Path:
        """Create an independent temporary copy of the project snapshot."""
        ws_id = f"{label}_{uuid.uuid4().hex[:12]}"
        target_dir = (self.settings.workspaces_dir / ws_id).resolve()
        target_dir.mkdir(parents=True, exist_ok=True)

        src_resolved = source_snapshot_dir.resolve()
        for item in src_resolved.rglob("*"):
            if item.is_symlink():
                continue
            rel = item.relative_to(src_resolved)
            if is_excluded_path(rel) and ".git" not in rel.parts:
                continue
            if item.is_dir():
                continue
            if is_secret_file(item):
                continue
            dest = target_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, dest)

        return target_dir

    def cleanup_workspace(self, workspace_dir: Path) -> None:
        """Remove a temporary isolated workspace safely."""
        try:
            resolved = workspace_dir.resolve()
            base = self.settings.workspaces_dir.resolve()
            resolved.relative_to(base)
            if resolved.exists():
                shutil.rmtree(resolved, ignore_errors=True)
        except Exception:
            pass

    def run_in_sandbox(
        self,
        workspace_dir: Path,
        command: str,
        timeout_seconds: int | None = None,
        allow_network: bool = False,
        approved_command: bool = False,
    ) -> SandboxExecutionResult:
        timeout = timeout_seconds or self.settings.rewind_sandbox_timeout_seconds
        return self.backend.execute(
            workspace_dir=workspace_dir,
            command=command,
            timeout_seconds=timeout,
            allow_network=allow_network,
            approved_command=approved_command,
        )
