"""Run backend pytest suite and frontend Vitest suite."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    venv_py = REPO_ROOT / ".venv" / "Scripts" / "python.exe"
    if not venv_py.exists():
        venv_py = Path(sys.executable)

    print("Running backend pytest suite...")
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "backend")
    be = subprocess.run(
        [str(venv_py), "-m", "pytest", str(REPO_ROOT / "backend" / "tests"), "-v"],
        env=env,
        cwd=str(REPO_ROOT),
        check=False,
    )

    print("\nRunning frontend Vitest suite...")
    npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
    fe = subprocess.run(
        [npm_cmd, "test"],
        cwd=str(REPO_ROOT / "frontend"),
        check=False,
    )

    return 0 if (be.returncode == 0 and fe.returncode == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
