# Architecture Overview

## Component Architecture

```text
+-------------------------------------------------------------------+
|                     React + TypeScript Dashboard                  |
|  Dashboard | Workspace | Live Investigation | Lab | Approval | ...|
+-------------------------------+-----------------------------------+
                                | REST + SSE (127.0.0.1:8000)
+-------------------------------v-----------------------------------+
|                        FastAPI Application                        |
|   projects | investigations | recovery | memory | system          |
+-------------------------------+-----------------------------------+
                                |
+-------------------------------v-----------------------------------+
|               Stateful Workflow Orchestrator (SQLite)             |
| CREATED -> ANALYZING -> REPRODUCING -> COLLECTING_EVIDENCE ->     |
| INVESTIGATING -> PLANNING -> TESTING_CANDIDATES -> VERIFYING ->   |
| AWAITING_APPROVAL -> APPLYING -> POST_VERIFICATION -> COMPLETED   |
+---+---------------+-------------------+------------------+--------+
    |               |                   |                  |
    v               v                   v                  v
Project         Failure &           Groq LLM +         Recovery,
Intelligence    Evidence            Recovery           Rollback &
(AST, Git,      Engines             Planner +          Memory
NetworkX)       (EV-xxx)            Verifier           (SQLite FTS5)
                    |                   |
                    +---------+---------+
                              |
                              v
             Isolated Docker Sandbox Engine
      (Non-root, no network, CPU/mem/timeout caps)
```

## State Machine & Checkpointing

Every investigation persists its current `WorkflowState`, `checkpoint_stage`, `evidence_json`, `hypotheses_json`, `timeline_json`, `metrics_json`, and `WorkflowLogRecord` rows in SQLite (`runtime/rewind_ai.db`). On server restart, `WorkflowOrchestrator.recover_interrupted_sessions()` detects in-flight sessions and resumes them from their saved checkpoint.
