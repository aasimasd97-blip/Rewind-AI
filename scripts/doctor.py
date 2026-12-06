"""Rewind AI comprehensive system diagnostic tool."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"


def check_cmd(cmd: list[str], timeout: int = 10) -> tuple[bool, str]:
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, check=False
        )
        raw = (proc.stdout or proc.stderr or "").replace("\x00", "").strip()
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        return proc.returncode == 0, lines[0] if lines else f"exit {proc.returncode}"
    except FileNotFoundError:
        return False, "not found on PATH"
    except Exception as exc:
        return False, str(exc)


def check_port_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) != 0


def main() -> int:
    print("=== Rewind AI System Doctor ===")
    warnings = 0
    blockers = 0

    def report(status: str, label: str, detail: str) -> None:
        nonlocal warnings, blockers
        if status == "WARNING":
            warnings += 1
        elif status in {"BLOCKED", "NOT CONFIGURED"}:
            blockers += 1
        print(f"[{status:<14}] {label:<28} {detail}")

    # 1. Python & Virtualenv
    py_ok = sys.version_info >= (3, 11)
    report(
        "READY" if py_ok else "WARNING",
        "Python interpreter",
        f"{sys.version.split()[0]} ({sys.executable})",
    )

    venv_py = REPO_ROOT / ".venv" / "Scripts" / "python.exe"
    if not venv_py.exists():
        venv_py = REPO_ROOT / ".venv" / "bin" / "python"
    if venv_py.exists():
        report("READY", "Virtual environment", str(venv_py))
    else:
        report("BLOCKED", "Virtual environment", "Missing .venv (run scripts\\setup.ps1)")

    # 2. pip check & core imports using venv_py
    target_py = str(venv_py if venv_py.exists() else sys.executable)
    pip_ok, pip_msg = check_cmd([target_py, "-m", "pip", "check"], timeout=20)
    report("READY" if pip_ok else "WARNING", "Python pip check", pip_msg)

    imp_ok, imp_msg = check_cmd(
        [
            target_py,
            "-c",
            "import fastapi, uvicorn, sqlalchemy, pydantic, groq, docker, git, networkx, packaging, pytest; print('All core packages importable')",
        ],
        timeout=15,
    )
    report("READY" if imp_ok else "BLOCKED", "Backend package imports", imp_msg)

    # 3. Node.js, npm, frontend deps
    node_ok, node_ver = check_cmd(["node", "--version"])
    npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
    npm_ok, npm_ver = check_cmd([npm_cmd, "--version"])
    report("READY" if node_ok else "BLOCKED", "Node.js", node_ver)
    report("READY" if npm_ok else "BLOCKED", "npm", npm_ver)

    fe_mods = REPO_ROOT / "frontend" / "node_modules"
    report(
        "READY" if fe_mods.exists() else "BLOCKED",
        "Frontend dependencies",
        str(fe_mods) if fe_mods.exists() else "Missing frontend/node_modules",
    )

    # 4. Git & WSL
    git_ok, git_ver = check_cmd(["git", "--version"])
    report("READY" if git_ok else "BLOCKED", "Git", git_ver)

    if os.name == "nt":
        wsl_ok, wsl_msg = check_cmd(["wsl", "--status"], timeout=8)
        report("READY" if wsl_ok else "WARNING", "WSL 2", wsl_msg)

    # 5. Docker CLI, Engine, SDK, Sandbox image
    docker_bin = shutil.which("docker")
    if docker_bin:
        d_cli_ok, d_cli_ver = check_cmd(["docker", "--version"])
        report("READY" if d_cli_ok else "BLOCKED", "Docker CLI", d_cli_ver)
        d_eng_ok, d_eng_msg = check_cmd(["docker", "info", "--format", "{{.ServerVersion}}"])
        report(
            "READY" if d_eng_ok else "BLOCKED",
            "Docker Engine",
            f"Server {d_eng_msg}" if d_eng_ok else f"Unavailable ({d_eng_msg})",
        )
        if d_eng_ok:
            img_ok, img_msg = check_cmd(["docker", "image", "inspect", "rewind-ai-sandbox:latest", "--format", "{{.Id}}"])
            report(
                "READY" if img_ok else "BLOCKED",
                "Sandbox image",
                f"rewind-ai-sandbox:latest ({img_msg[:19]})"
                if img_ok
                else "Missing rewind-ai-sandbox:latest",
            )
        else:
            report("BLOCKED", "Sandbox image", "Cannot verify while Docker Engine is stopped")
    else:
        report("BLOCKED", "Docker CLI", "Not installed (Install Docker Desktop)")
        report("BLOCKED", "Docker Engine", "Docker CLI not present")
        report("BLOCKED", "Sandbox image", "Docker CLI not present")

    # Check Docker SDK + Groq + SQLite + Directories via backend context
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))

    try:
        from app.config import get_settings
        from app.database.session import engine, init_db
        from app.engines.sandbox import DockerSandboxBackend
        from app.llm.groq_client import GroqClientService
        from sqlalchemy import text

        settings = get_settings()
        _ = settings.runtime_path
        _ = settings.projects_dir
        _ = settings.workspaces_dir
        _ = settings.backups_dir
        report("READY", "Required directories", str(settings.runtime_path))

        init_db()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1")).fetchone()
            conn.execute(text("SELECT count(*) FROM recovery_memory_fts")).fetchone()
        report("READY", "SQLite + FTS5", settings.database_url)

        ds = DockerSandboxBackend().get_status()
        report(
            "READY" if (ds.daemon_running and ds.image_present) else "BLOCKED",
            "Docker SDK connectivity",
            ds.message,
        )

        gs = GroqClientService().get_status()
        if not gs.api_key_present:
            report("NOT CONFIGURED", "Groq API key", "Missing GROQ_API_KEY in .env")
        elif not gs.configured:
            report("BLOCKED", "Groq API connectivity", gs.status_message)
        else:
            report(
                "READY",
                "Groq API connectivity",
                f"Selected '{gs.selected_model}' ({len(gs.available_models)} models)",
            )
    except Exception as exc:
        report("BLOCKED", "Backend diagnostics", str(exc))

    # 6. Ports 8000 & 5173 availability
    p8000 = check_port_available(8000)
    p5173 = check_port_available(5173)
    report("READY" if p8000 else "WARNING", "Port 8000 (backend)", "Available" if p8000 else "In use")
    report("READY" if p5173 else "WARNING", "Port 5173 (frontend)", "Available" if p5173 else "In use")

    overall = "READY" if blockers == 0 and warnings == 0 else ("PARTIAL / BLOCKED" if blockers > 0 else "READY WITH WARNINGS")
    print(f"\nOverall readiness: {overall} (blockers={blockers}, warnings={warnings})")
    return 0 if blockers == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
