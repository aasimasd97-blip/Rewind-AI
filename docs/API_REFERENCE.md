# API Reference

FastAPI serves interactive OpenAPI documentation at `http://127.0.0.1:8000/docs` when running.

## Projects (`/api/projects`)
- `POST /api/projects/import/local` — Import local directory into an isolated snapshot copy.
- `POST /api/projects/import/zip` — Upload and safely extract `.zip` archive.
- `POST /api/projects/import/git` — Clone HTTPS Git repo (requires `"authorized": true`).
- `GET /api/projects` — List imported projects.
- `GET /api/projects/{project_id}` — Get project metadata and intelligence report.
- `GET /api/projects/{project_id}/tree` — Get sanitized file tree.
- `GET /api/projects/{project_id}/file?path=...` — Read file with secret redaction.
- `GET /api/projects/{project_id}/graph` — Get module & dependency graph nodes/edges.
- `DELETE /api/projects/{project_id}` — Delete project and its snapshot workspace.

## Investigations (`/api/investigations`)
- `POST /api/investigations` — Create and launch an investigation workflow.
- `GET /api/investigations` — List all investigations.
- `GET /api/investigations/{investigation_id}` — Get full investigation details, evidence, hypotheses, timeline, metrics.
- `POST /api/investigations/{investigation_id}/cancel` — Request workflow cancellation.
- `POST /api/investigations/{investigation_id}/resume` — Resume or re-run from checkpoint.
- `GET /api/investigations/{investigation_id}/logs` — Retrieve persisted workflow logs.
- `GET /api/investigations/{investigation_id}/events` — SSE stream for real-time updates.
- `GET /api/investigations/{investigation_id}/evidence` — Retrieve collected `EV-xxx` items.
- `GET /api/investigations/{investigation_id}/hypotheses` — Retrieve root-cause hypotheses.
- `GET /api/investigations/{investigation_id}/candidates` — Retrieve ranked recovery candidates.
- `POST /api/investigations/{investigation_id}/candidates/select` — Select candidate for approval.
- `POST /api/investigations/{investigation_id}/approve` — Explicitly approve and apply recovery transaction.

## Transactions & Rollback (`/api/transactions`)
- `GET /api/transactions` — List recovery transactions.
- `GET /api/transactions/{transaction_id}` — Get transaction details.
- `POST /api/transactions/{transaction_id}/rollback` — Restore original files (detects conflicts).

## Recovery Memory (`/api/memory`)
- `GET /api/memory?q=...` — Browse or FTS5-search past recovery experiences.
- `DELETE /api/memory/{memory_id}` — Delete memory entry.

## System (`/api/system`)
- `GET /api/system/health` — Overall health, Python, Git, Docker, and Groq status.
- `GET /api/system/docker` — Docker daemon & sandbox image status.
- `GET /api/system/groq` — Groq connectivity & dynamically discovered models.
- `GET /api/system/stats` — Operational evaluation metrics.
- `GET /api/system/settings` / `PUT /api/system/settings` — Read/update settings.
