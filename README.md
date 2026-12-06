# Rewind AI – Intelligent Software Failure Investigation and Verified Recovery System

Rewind AI is an engineering platform that investigates failing Python software projects, reproduces failures in isolated sandboxes, collects traceable deterministic evidence, formulates root-cause hypotheses, generates multiple typed recovery candidates, tests and verifies each candidate independently against real command and regression outputs, enforces human approval with unified diffs, applies patches atomically with SHA-256 backups, and supports conflict-aware transaction rollback.

## Core Workflow

```text
Project Import -> Failure Reproduction -> Evidence Collection -> Root Cause Investigation
  -> Recovery Planning -> Isolated Candidate Testing -> Deterministic Verification
  -> User Approval -> Recovery Application -> Post-Verification & Rollback Support
```

## Key Features & Architecture

1. **Project Intelligence Engine** (`backend/app/engines/project_intelligence.py`)
   - Imports local directories, ZIP archives, or explicitly authorized HTTPS Git repositories.
   - Automatically excludes `.venv`, `venv`, `node_modules`, `__pycache__`, build artifacts, large binaries, and secret files (`.env`, `*.pem`, `*.key`, etc.).
   - Parses Python ASTs, builds an internal & external dependency graph (NetworkX + React Flow), detects syntax errors and circular imports, and inspects Git status/commits.
2. **Failure Reproduction Engine** (`backend/app/engines/failure_reproduction.py`)
   - Suggests safe startup/test commands and reproduces failures inside isolated Docker containers.
   - Captures stdout, stderr, exit code, duration, timeout status, and extracted tracebacks.
3. **Evidence Collection Engine** (`backend/app/engines/evidence_collection.py`)
   - Assigns traceable IDs (`EV-001`, `EV-002`, ...) across 14 deterministic error recognizers (`ModuleNotFoundError`, `ImportError`, `SyntaxError`, `NameError`, `AttributeError`, `TypeError`, `KeyError`, `FileNotFoundError`, dependency conflicts, missing config vars, invalid file paths, circular imports, incorrect entry points, failed assertions).
4. **Root Cause Investigation Engine** (`backend/app/engines/root_cause.py`)
   - Deterministic analysis runs first; optional Groq LLM reasoning (`backend/app/llm/groq_client.py`) receives only redacted relevant excerpts and returns Pydantic-validated hypotheses (`unverified` until execution verifies them).
5. **Recovery Planning Engine** (`backend/app/engines/recovery_planner.py`)
   - Produces multiple independent, typed recovery actions (`TypedRecoveryAction`) validated against `sandbox/execution_policy.json`, with unified diffs computed on isolated copies.
6. **Isolated Sandbox Execution Engine** (`backend/app/engines/sandbox.py`)
   - Executes untrusted code strictly inside non-root Docker containers (`network_disabled=True`, `cap_drop=["ALL"]`, `no-new-privileges`, memory/CPU/PID/timeout limits, no `docker.sock` mount).
   - When Docker is unavailable, operates in safe **Read-Only Investigation Mode** and never silently executes untrusted code on the host.
7. **Deterministic Verification & Ranking Engine** (`backend/app/engines/verification.py`)
   - Tests candidates in parallel isolated copies (`max_parallel_candidates=2` by default) using AST checks, original command execution (or bounded HTTP readiness probes for servers), `pytest` regression suites, `pip check`, and unexpected-file-mutation checks.
   - Ranks candidates deterministically by verification status, zero regressions, and minimal change footprint.
8. **Recovery Application & Automatic Rollback** (`backend/app/engines/recovery.py`, `rollback.py`)
   - Requires explicit user approval, verifies snapshot SHA-256 integrity, backs up modified files, applies patches atomically, runs post-verification, and automatically rolls back if post-verification fails without conflicting user edits.
9. **Recovery Memory Engine** (`backend/app/engines/recovery_memory.py`)
   - Persistent SQLite + FTS5 knowledge store with normalized error fingerprints (no vector embeddings required).
10. **Stateful Workflow Orchestrator** (`backend/app/orchestration/workflow.py`)
    - Persistent SQLite state machine with checkpoints, cancellation, server-restart recovery, and SSE live event streaming.

## Technology Stack

- **Backend**: Python 3.11+ (verified on 3.13.5), FastAPI, Uvicorn, Pydantic, SQLAlchemy, SQLite (WAL + FTS5)
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, Lucide React, `@xyflow/react`, Recharts
- **AI**: Official `groq` Python SDK with dynamic model discovery, structured JSON outputs, and credential redaction
- **Analysis & Isolation**: GitPython, Python `ast`, NetworkX, Packaging, Ruff, Pytest, Docker SDK for Python

## Prerequisites (Windows)

- **Python 3.11+**
- **Node.js 20+ & npm**
- **Git**
- **Docker Desktop for Windows** (required for isolated container execution; without Docker, Rewind AI runs in safe read-only investigation mode)
- **Groq API Key** (optional; enables LLM-assisted root-cause reasoning and recovery planning)

## Windows Installation & Setup

### Automated Setup (PowerShell)

```powershell
.\scripts\setup.ps1
```

### Manual Setup (CMD)

```cmd
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r backend\requirements.txt
copy .env.example .env
cd frontend
npm install
cd ..
python fixtures\init_git_fixture.py
python scripts\doctor.py
```

### Groq Configuration

Set `GROQ_API_KEY` in your environment or `.env` file. Leave `GROQ_DEFAULT_MODEL` empty to auto-select from models dynamically discovered from Groq, or choose a discovered model in the **Settings** UI.

### Docker Sandbox Setup

```cmd
docker build -t rewind-ai-sandbox:latest -f sandbox/Dockerfile .
```

## Startup Commands

### Quick Launch (Recommended — Two Commands)

Terminal 1 (Backend on `127.0.0.1:8000` + Swagger at `/docs`):

```cmd
start_backend.bat
```

Terminal 2 (Frontend on `127.0.0.1:5173`):

```cmd
start_frontend.bat
```

### PowerShell Launcher

```powershell
.\scripts\start.ps1
```

### Manual Startup (CMD)

Terminal 1 (Backend on `127.0.0.1:8000`):

```cmd
.venv\Scripts\activate.bat
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Terminal 2 (Frontend on `127.0.0.1:5173`):

```cmd
cd frontend
npm run dev
```

Open `http://127.0.0.1:5173` in your browser (API docs at `http://127.0.0.1:8000/docs`).

## Running Tests & Diagnostics

```cmd
.venv\Scripts\python.exe scripts\doctor.py
.venv\Scripts\python.exe scripts\run_tests.py
```

## Implemented Capabilities & Known Limitations

- **Implemented**: All 10 backend engines, 30 FastAPI REST/SSE endpoints, SQLite persistence + FTS5 memory, security guards, 10 real broken Python fixtures, 9-page React dashboard, and automated unit/integration/security/frontend tests.
- **Known Limitations**:
  - Live container execution of untrusted projects requires Docker Desktop running with `rewind-ai-sandbox:latest` built; otherwise the system operates in read-only investigation mode (`BLOCKED` execution status).
  - External pip dependency installation inside candidates requires explicit user authorization for sandbox network access.
  - Initial release prioritizes Python projects.

## Further Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Security](docs/SECURITY.md)
- [API Reference](docs/API_REFERENCE.md)
- [Testing Guide](docs/TESTING.md)
- [Demo Guide](docs/DEMO_GUIDE.md)
- [Implementation Status](docs/IMPLEMENTATION_STATUS.md)
