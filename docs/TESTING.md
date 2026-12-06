# Testing Guide

## Automated Test Suites

Run both backend and frontend test suites with:

```cmd
.venv\Scripts\python.exe scripts\run_tests.py
```

Or run them individually:

### Backend (`pytest`)

```cmd
set PYTHONPATH=backend
.venv\Scripts\python.exe -m pytest backend\tests -v
```

- `backend/tests/test_unit_engines.py`: Project scanning, exclusions, AST dependency graph, evidence extraction, root-cause and candidate generation, deterministic ranking, recovery memory FTS5 search & deletion.
- `backend/tests/test_security.py`: Path traversal, ZIP-slip, ZIP bomb limits, command guard policy, secret redaction, Git URL validation, symlink protection, unauthorized recovery rejection, and rollback conflict detection.
- `backend/tests/test_integration_workflow.py`: Docker hardening flags & unavailable fallback, end-to-end fixture recovery & rollback, FastAPI REST API endpoints, and optional live Groq API connectivity.

### Frontend (`vitest` & TypeScript)

```cmd
cd frontend
npm run build
npm test
```

## Notes on Isolation & External Dependencies

- **Docker Desktop**: When Docker Desktop is not installed or running on the host, `TestIsolatedSubprocessBackend` (scoped strictly inside `backend/tests/test_integration_workflow.py`) executes the demo fixture verification loop in isolated temp directories, while `test_docker_backend_hardening_options_and_unavailable_graceful` verifies both real Docker unavailability blocking (`status="blocked"`) and mocked Docker SDK hardening flags (`network_disabled=True`, `privileged=False`, `cap_drop=["ALL"]`, `user="10001:10001"`, no `docker.sock`).
- **Live Groq API**: `test_groq_live_connectivity_if_configured` verifies real Groq model discovery and structured Pydantic output when a valid `GROQ_API_KEY` is configured in `.env`.
- **Windows Symlink Privilege**: `test_symlink_rejected_in_safe_resolve` skips automatically on Windows accounts without symlink creation privilege; path traversal (`..` / absolute) and ZIP-slip protections are always tested.
