"""Persistent stateful workflow orchestrator with checkpoints, cancellation, and SSE events."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.database.models import (
    CandidateRecord,
    InvestigationRecord,
    ProjectRecord,
    WorkflowLogRecord,
)
from app.database import session as db_session
from app.engines.evidence_collection import EvidenceCollectionEngine
from app.engines.failure_reproduction import FailureReproductionEngine
from app.engines.project_intelligence import ProjectIntelligenceEngine
from app.engines.recovery_memory import RecoveryMemoryEngine
from app.engines.recovery_planner import RecoveryPlanningEngine
from app.engines.root_cause import RootCauseInvestigationEngine
from app.engines.sandbox import SandboxExecutionEngine
from app.engines.timeline import DigitalTimelineEngine
from app.engines.verification import DeterministicVerificationEngine
from app.llm.groq_client import GroqClientService
from app.schemas.common import (
    CandidateExecutionStatus,
    VerificationStatus,
    WorkflowState,
)
from app.schemas.investigation import (
    EvidenceItem,
    InvestigationConstraints,
    InvestigationMetrics,
    ReproductionResult,
    RootCauseHypothesis,
    TimelineEvent,
)
from app.schemas.project import ProjectIntelligenceReport
from app.schemas.recovery import TypedRecoveryAction, VerificationReport


class WorkflowEventBus:
    """Thread-safe pub/sub event bus bridging background worker threads to async SSE clients."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]]] = defaultdict(list)

    def subscribe(
        self, investigation_id: str, loop: asyncio.AbstractEventLoop
    ) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        with self._lock:
            self._subscribers[investigation_id].append((loop, q))
        return q

    def unsubscribe(
        self, investigation_id: str, q: asyncio.Queue[dict[str, Any]]
    ) -> None:
        with self._lock:
            subs = self._subscribers.get(investigation_id, [])
            self._subscribers[investigation_id] = [
                (lp, queue) for (lp, queue) in subs if queue is not q
            ]

    def publish(self, investigation_id: str, event: dict[str, Any]) -> None:
        with self._lock:
            subs = list(self._subscribers.get(investigation_id, []))
        for loop, q in subs:
            try:
                loop.call_soon_threadsafe(q.put_nowait, event)
            except Exception:
                pass


event_bus = WorkflowEventBus()


class WorkflowOrchestrator:
    """Drives investigation sessions through persistent checkpointed stages."""

    def __init__(
        self,
        sandbox: SandboxExecutionEngine | None = None,
        llm_client: GroqClientService | None = None,
    ) -> None:
        self.sandbox = sandbox or SandboxExecutionEngine()
        self.llm = llm_client or GroqClientService()
        self.intelligence_engine = ProjectIntelligenceEngine()
        self.repro_engine = FailureReproductionEngine(self.sandbox)
        self.evidence_engine = EvidenceCollectionEngine()
        self.timeline_engine = DigitalTimelineEngine(self.sandbox)
        self.root_cause_engine = RootCauseInvestigationEngine(self.llm)
        self.planner_engine = RecoveryPlanningEngine(self.sandbox, self.llm)
        self.verifier_engine = DeterministicVerificationEngine(self.sandbox)
        self.memory_engine = RecoveryMemoryEngine()

    def start_background(self, investigation_id: str) -> None:
        thread = threading.Thread(
            target=self.run_investigation,
            args=(investigation_id,),
            daemon=True,
            name=f"inv-{investigation_id[:8]}",
        )
        thread.start()

    def recover_interrupted_sessions(self) -> int:
        """Mark or resume sessions interrupted mid-execution when the server restarted."""
        in_flight = {
            WorkflowState.IMPORTING.value,
            WorkflowState.ANALYZING.value,
            WorkflowState.REPRODUCING.value,
            WorkflowState.COLLECTING_EVIDENCE.value,
            WorkflowState.INVESTIGATING.value,
            WorkflowState.PLANNING.value,
            WorkflowState.TESTING_CANDIDATES.value,
            WorkflowState.VERIFYING.value,
        }
        resumed = 0
        db = db_session.SessionLocal()
        try:
            rows = (
                db.query(InvestigationRecord)
                .filter(InvestigationRecord.status.in_(in_flight))
                .all()
            )
            for inv in rows:
                self._log(
                    db,
                    inv.id,
                    inv.status,
                    "WARNING",
                    f"Resuming interrupted session from checkpoint '{inv.checkpoint_stage or inv.status}'.",
                )
                self.start_background(inv.id)
                resumed += 1
        finally:
            db.close()
        return resumed

    def run_investigation(self, investigation_id: str) -> None:
        """Execute investigation pipeline synchronously (intended for background thread or direct test call)."""
        db = db_session.SessionLocal()
        overall_start = time.perf_counter()
        try:
            inv = (
                db.query(InvestigationRecord)
                .filter(InvestigationRecord.id == investigation_id)
                .first()
            )
            if inv is None:
                return
            project = (
                db.query(ProjectRecord)
                .filter(ProjectRecord.id == inv.project_id)
                .first()
            )
            if project is None:
                self._fail(db, inv, "Associated project not found.")
                return

            constraints = InvestigationConstraints.model_validate_json(
                inv.constraints_json or "{}"
            )
            metrics = InvestigationMetrics.model_validate_json(
                inv.metrics_json or "{}"
            )
            workspace_path = Path(project.workspace_path).resolve()
            source_path = (
                Path(project.source_path).resolve()
                if project.source_path and Path(project.source_path).exists()
                else None
            )

            # Determine resume start point from checkpoint_stage
            stage_order = [
                WorkflowState.ANALYZING.value,
                WorkflowState.REPRODUCING.value,
                WorkflowState.COLLECTING_EVIDENCE.value,
                WorkflowState.INVESTIGATING.value,
                WorkflowState.PLANNING.value,
                WorkflowState.TESTING_CANDIDATES.value,
                WorkflowState.VERIFYING.value,
            ]
            start_idx = 0
            if inv.checkpoint_stage in stage_order:
                start_idx = stage_order.index(inv.checkpoint_stage)

            intelligence = ProjectIntelligenceReport.model_validate_json(
                project.intelligence_json
            )
            timeline: list[TimelineEvent] = [
                TimelineEvent.model_validate(t)
                for t in json.loads(inv.timeline_json or "[]")
            ]
            if not timeline:
                timeline = self.timeline_engine.build_initial_timeline(intelligence)

            reproduction: ReproductionResult | None = (
                ReproductionResult.model_validate_json(inv.reproduction_json)
                if inv.reproduction_json and inv.reproduction_json != "{}"
                else None
            )
            evidence: list[EvidenceItem] = [
                EvidenceItem.model_validate(e)
                for e in json.loads(inv.evidence_json or "[]")
            ]
            hypotheses: list[RootCauseHypothesis] = [
                RootCauseHypothesis.model_validate(h)
                for h in json.loads(inv.hypotheses_json or "[]")
            ]

            cancel_lock = threading.Lock()

            def is_cancelled() -> bool:
                with cancel_lock:
                    check_db = db_session.SessionLocal()
                    try:
                        row = (
                            check_db.query(InvestigationRecord.cancel_requested)
                            .filter(InvestigationRecord.id == investigation_id)
                            .first()
                        )
                        return bool(row[0]) if row else False
                    finally:
                        check_db.close()

            # Stage 1: ANALYZING
            if start_idx <= 0:
                if is_cancelled():
                    return self._cancel(db, inv)
                self._transition(db, inv, WorkflowState.ANALYZING, "Refreshing project intelligence...")
                intelligence = self.intelligence_engine.analyze_project(
                    project.id, project.name, workspace_path, source_path
                )
                project.intelligence_json = intelligence.model_dump_json()
                project.framework = intelligence.detected_framework
                project.entry_point = intelligence.entry_point
                inv.checkpoint_stage = WorkflowState.REPRODUCING.value
                db.commit()

            # Stage 2: REPRODUCING
            if start_idx <= 1:
                if is_cancelled():
                    return self._cancel(db, inv)
                self._transition(db, inv, WorkflowState.REPRODUCING, "Reproducing failure inside isolated sandbox...")
                cmd = self.repro_engine.select_command(inv.failing_command, intelligence)
                inv.failing_command = cmd
                reproduction = self.repro_engine.reproduce(
                    snapshot_dir=workspace_path,
                    command=cmd,
                    constraints=constraints,
                    user_traceback=inv.error_traceback,
                )
                inv.reproduction_json = reproduction.model_dump_json()
                metrics.reproduction_duration_ms = reproduction.duration_ms
                timeline.append(
                    self.timeline_engine.make_event(
                        "failure_reproduction",
                        f"Failure reproduction: {reproduction.status}",
                        (
                            f"Command: {cmd or 'none'} | Exit: {reproduction.exit_code} | "
                            f"Mode: {reproduction.isolation_mode}"
                        ),
                        {"blocked_reason": reproduction.blocked_reason},
                    )
                )
                if constraints.run_git_bisect and source_path and cmd:
                    bisect = self.timeline_engine.investigate_git_regression(
                        source_path, cmd, timeout_seconds=constraints.timeout_seconds
                    )
                    if bisect.get("culprit_commit"):
                        c = bisect["culprit_commit"]
                        timeline.append(
                            self.timeline_engine.make_event(
                                "git_bisect_culprit",
                                f"Regression introduced in {c['short_sha']}",
                                f"Commit '{c['message']}' by {c['author']}",
                                c,
                            )
                        )
                inv.timeline_json = json.dumps([t.model_dump(mode="json") for t in timeline])
                inv.checkpoint_stage = WorkflowState.COLLECTING_EVIDENCE.value
                db.commit()
                self._log(
                    db,
                    inv.id,
                    WorkflowState.REPRODUCING.value,
                    "INFO" if reproduction.reproduced else "WARNING",
                    reproduction.blocked_reason
                    or f"Reproduction finished with status={reproduction.status} (exit={reproduction.exit_code}).",
                )

            # Stage 3: COLLECTING_EVIDENCE
            if start_idx <= 2:
                if is_cancelled():
                    return self._cancel(db, inv)
                self._transition(db, inv, WorkflowState.COLLECTING_EVIDENCE, "Collecting deterministic failure evidence...")
                evidence = self.evidence_engine.collect(
                    workspace_path=workspace_path,
                    intelligence=intelligence,
                    reproduction=reproduction,
                    user_traceback=inv.error_traceback,
                    log_excerpt=inv.log_excerpt,
                    failing_command=inv.failing_command,
                )
                inv.evidence_json = json.dumps([e.model_dump(mode="json") for e in evidence])
                timeline.append(
                    self.timeline_engine.make_event(
                        "evidence_collected",
                        f"Collected {len(evidence)} evidence item(s)",
                        ", ".join(e.evidence_id for e in evidence[:8]) or "No specific anomalies extracted",
                    )
                )
                inv.timeline_json = json.dumps([t.model_dump(mode="json") for t in timeline])
                inv.checkpoint_stage = WorkflowState.INVESTIGATING.value
                db.commit()

            # Stage 4: INVESTIGATING
            if start_idx <= 3:
                if is_cancelled():
                    return self._cancel(db, inv)
                self._transition(db, inv, WorkflowState.INVESTIGATING, "Investigating root causes (memory + deterministic + Groq)...")
                mem_rows = self.memory_engine.search_similar(db, evidence=evidence, limit=3)
                mem_dicts = [
                    {
                        "id": m.id,
                        "error_type": m.error_type,
                        "root_cause_summary": m.root_cause_summary,
                        "outcome": m.outcome,
                    }
                    for m in mem_rows
                ]
                hypotheses, llm_stats = self.root_cause_engine.investigate(
                    workspace_path=workspace_path,
                    intelligence=intelligence,
                    evidence=evidence,
                    reproduction=reproduction,
                    memory_matches=mem_dicts,
                    preferred_model=constraints.preferred_model,
                )
                metrics.llm_requests += int(llm_stats.get("requests", 0))
                metrics.llm_prompt_tokens += int(llm_stats.get("prompt_tokens", 0))
                metrics.llm_completion_tokens += int(llm_stats.get("completion_tokens", 0))
                metrics.llm_total_tokens += int(llm_stats.get("total_tokens", 0))
                inv.hypotheses_json = json.dumps([h.model_dump(mode="json") for h in hypotheses])
                timeline.append(
                    self.timeline_engine.make_event(
                        "root_cause_investigation",
                        f"Formulated {len(hypotheses)} root-cause hypothesis(es)",
                        hypotheses[0].cause_description[:160] if hypotheses else "No root-cause hypothesis generated",
                    )
                )
                inv.timeline_json = json.dumps([t.model_dump(mode="json") for t in timeline])
                inv.checkpoint_stage = WorkflowState.PLANNING.value
                db.commit()

            # Stage 5: PLANNING
            if start_idx <= 4:
                if is_cancelled():
                    return self._cancel(db, inv)
                self._transition(db, inv, WorkflowState.PLANNING, "Generating validated recovery candidates...")
                planned, plan_llm_stats = self.planner_engine.plan_candidates(
                    investigation_id=inv.id,
                    workspace_path=workspace_path,
                    intelligence=intelligence,
                    evidence=evidence,
                    hypotheses=hypotheses,
                    failing_command=inv.failing_command,
                    max_candidates=constraints.max_candidates,
                    preferred_model=constraints.preferred_model,
                    source_path=source_path,
                    problem_description=inv.problem_description,
                )
                metrics.llm_requests += int(plan_llm_stats.get("requests", 0))
                metrics.llm_prompt_tokens += int(plan_llm_stats.get("prompt_tokens", 0))
                metrics.llm_completion_tokens += int(plan_llm_stats.get("completion_tokens", 0))
                metrics.llm_total_tokens += int(plan_llm_stats.get("total_tokens", 0))

                # Replace any existing unfinished candidates on retry
                db.query(CandidateRecord).filter(
                    CandidateRecord.investigation_id == inv.id
                ).delete()
                for c in planned:
                    db.add(
                        CandidateRecord(
                            id=c["id"],
                            investigation_id=inv.id,
                            title=c["title"],
                            description=c["description"],
                            hypothesis_id=c["hypothesis_id"],
                            supporting_evidence_ids_json=json.dumps(c["supporting_evidence_ids"]),
                            actions_json=json.dumps(
                                [a.model_dump(mode="json") for a in c["actions"]]
                            ),
                            unified_diff=c["unified_diff"],
                            proposed_files_json=json.dumps(c["proposed_files"]),
                            dependency_changes_json=json.dumps(c["dependency_changes"]),
                            required_commands_json=json.dumps(c["required_commands"]),
                            expected_result=c["expected_result"],
                            potential_side_effects=c["potential_side_effects"],
                            rollback_procedure=c["rollback_procedure"],
                            execution_status=CandidateExecutionStatus.PENDING.value,
                            verification_status=VerificationStatus.INSUFFICIENT.value,
                            changed_files_count=c["changed_files_count"],
                            changed_lines_count=c["changed_lines_count"],
                        )
                    )
                inv.checkpoint_stage = WorkflowState.TESTING_CANDIDATES.value
                db.commit()
                self._log(
                    db,
                    inv.id,
                    WorkflowState.PLANNING.value,
                    "INFO",
                    f"Generated {len(planned)} recovery candidate(s) with validated unified diffs.",
                )

                if plan_llm_stats.get("reason"):
                    self._log(db, inv.id, WorkflowState.PLANNING.value, "WARNING",
                              "Groq planning did not produce a structured response (check provider settings and quota).")
                for reason in plan_llm_stats.get("rejected_plans", []):
                    self._log(db, inv.id, WorkflowState.PLANNING.value, "WARNING",
                              "Candidate rejected during patch validation: " + reason)
                if not planned:
                    inv.selected_candidate_id = None
                    inv.checkpoint_stage = WorkflowState.REPRODUCING.value
                    db.commit()
                    detail = (f"Reproduction status={reproduction.status}, exit={reproduction.exit_code}. "
                              if reproduction else "No reproduction result. ")
                    if reproduction and reproduction.blocked_reason:
                        detail += reproduction.blocked_reason + " "
                    return self._fail(db, inv, detail + "No applicable recovery candidates were generated. Review terminal output and planning logs.")

            # Stage 6 & 7: TESTING_CANDIDATES -> VERIFYING
            if start_idx <= 6:
                if is_cancelled():
                    return self._cancel(db, inv)
                self._transition(
                    db,
                    inv,
                    WorkflowState.TESTING_CANDIDATES,
                    "Running recovery candidates in parallel isolated sandboxes...",
                )
                cand_rows = (
                    db.query(CandidateRecord)
                    .filter(CandidateRecord.investigation_id == inv.id)
                    .all()
                )
                cand_dicts = [
                    {
                        "id": cr.id,
                        "title": cr.title,
                        "description": cr.description,
                        "actions": [
                            TypedRecoveryAction.model_validate(a)
                            for a in json.loads(cr.actions_json or "[]")
                        ],
                        "dependency_changes": json.loads(cr.dependency_changes_json or "[]"),
                        "required_commands": json.loads(cr.required_commands_json or "[]"),
                        "changed_files_count": cr.changed_files_count,
                        "changed_lines_count": cr.changed_lines_count,
                    }
                    for cr in cand_rows
                ]

                evaluated = self.verifier_engine.execute_and_verify_candidates(
                    snapshot_dir=workspace_path,
                    candidates=cand_dicts,
                    intelligence=intelligence,
                    reproduction=reproduction,
                    failing_command=inv.failing_command,
                    constraints=constraints,
                    cancel_check=is_cancelled,
                )

                self._transition(db, inv, WorkflowState.VERIFYING, "Ranking verified recovery candidates...")
                by_id = {c["id"]: c for c in evaluated}
                verified_count = 0
                failed_count = 0
                cand_total_ms = 0

                for cr in cand_rows:
                    ev_c = by_id.get(cr.id)
                    if not ev_c:
                        continue
                    report: VerificationReport = ev_c["verification_report"]
                    cr.execution_status = ev_c["execution_status"].value
                    cr.verification_status = report.status.value
                    cr.execution_logs = ev_c.get("execution_logs", "")
                    cr.verification_report_json = report.model_dump_json()
                    cr.rank_score = ev_c.get("rank_score", 0.0)
                    cr.rank_position = ev_c.get("rank_position", 999)
                    cr.rank_reasons_json = json.dumps(ev_c.get("rank_reasons", []))
                    cr.duration_ms = ev_c.get("duration_ms", 0)
                    cand_total_ms += cr.duration_ms

                    if report.status in {
                        VerificationStatus.VERIFIED,
                        VerificationStatus.PARTIALLY_VERIFIED,
                    }:
                        verified_count += 1
                    elif report.status == VerificationStatus.FAILED:
                        failed_count += 1

                    # Record experience into Recovery Memory
                    outcome = (
                        "SUCCESS"
                        if report.status == VerificationStatus.VERIFIED
                        else "FAILED"
                    )
                    self.memory_engine.record_experience(
                        db=db,
                        intelligence=intelligence,
                        evidence=evidence,
                        candidate=ev_c,
                        root_cause_summary=(
                            hypotheses[0].cause_description
                            if hypotheses
                            else "Failure investigation"
                        ),
                        outcome=outcome,
                        duration_ms=cr.duration_ms,
                        investigation_id=inv.id,
                    )

                metrics.candidate_execution_total_ms = cand_total_ms
                metrics.verified_candidates_count = verified_count
                metrics.failed_candidates_count = failed_count
                metrics.investigation_duration_ms = int(
                    (time.perf_counter() - overall_start) * 1000
                )

                top_ranked = sorted(evaluated, key=lambda x: x.get("rank_position", 999))
                eligible = [c for c in top_ranked if c["verification_report"].status in {
                    VerificationStatus.VERIFIED, VerificationStatus.PARTIALLY_VERIFIED
                }]
                inv.selected_candidate_id = eligible[0]["id"] if eligible else None

                timeline.append(
                    self.timeline_engine.make_event(
                        "candidates_verified",
                        f"Evaluated {len(evaluated)} candidate(s): {verified_count} verified",
                        f"Failed: {failed_count} | Total execution: {cand_total_ms}ms",
                    )
                )
                inv.timeline_json = json.dumps([t.model_dump(mode="json") for t in timeline])
                inv.metrics_json = metrics.model_dump_json()
                inv.checkpoint_stage = WorkflowState.AWAITING_APPROVAL.value
                db.commit()

            if is_cancelled():
                return self._cancel(db, inv)

            eligible = db.query(CandidateRecord).filter(
                CandidateRecord.investigation_id == inv.id,
                CandidateRecord.verification_status.in_([
                    VerificationStatus.VERIFIED.value, VerificationStatus.PARTIALLY_VERIFIED.value
                ]),
            ).first()
            if eligible is None:
                inv.selected_candidate_id = None
                inv.checkpoint_stage = WorkflowState.REPRODUCING.value
                db.commit()
                return self._fail(db, inv, "No recovery candidate passed verification. Review Recovery Laboratory and execution logs.")
            self._transition(
                db,
                inv,
                WorkflowState.AWAITING_APPROVAL,
                "Investigation complete. Ready for human review and approval.",
            )
        except Exception as exc:
            db.rollback()
            inv = (
                db.query(InvestigationRecord)
                .filter(InvestigationRecord.id == investigation_id)
                .first()
            )
            if inv:
                self._fail(db, inv, str(exc))
        finally:
            db.close()

    def _transition(
        self, db: Session, inv: InvestigationRecord, state: WorkflowState, message: str
    ) -> None:
        inv.status = state.value
        inv.updated_at = datetime.now(timezone.utc)
        db.commit()
        self._log(db, inv.id, state.value, "INFO", message)
        event_bus.publish(
            inv.id,
            {
                "type": "state_change",
                "investigation_id": inv.id,
                "status": state.value,
                "message": message,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    def _log(
        self,
        db: Session,
        investigation_id: str,
        stage: str,
        level: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        entry = WorkflowLogRecord(
            investigation_id=investigation_id,
            stage=stage,
            level=level,
            message=message,
            details_json=json.dumps(details or {}),
        )
        db.add(entry)
        db.commit()
        event_bus.publish(
            investigation_id,
            {
                "type": "log",
                "investigation_id": investigation_id,
                "stage": stage,
                "level": level,
                "message": message,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    def _cancel(self, db: Session, inv: InvestigationRecord) -> None:
        inv.status = WorkflowState.CANCELLED.value
        inv.completed_at = datetime.now(timezone.utc)
        db.commit()
        self._log(db, inv.id, WorkflowState.CANCELLED.value, "WARNING", "Investigation cancelled by user.")
        event_bus.publish(
            inv.id,
            {
                "type": "state_change",
                "investigation_id": inv.id,
                "status": WorkflowState.CANCELLED.value,
                "message": "Investigation cancelled by user.",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    def _fail(self, db: Session, inv: InvestigationRecord, error_msg: str) -> None:
        inv.status = WorkflowState.FAILED.value
        inv.error_message = error_msg
        inv.completed_at = datetime.now(timezone.utc)
        db.commit()
        self._log(db, inv.id, WorkflowState.FAILED.value, "ERROR", f"Investigation failed: {error_msg}")
        event_bus.publish(
            inv.id,
            {
                "type": "state_change",
                "investigation_id": inv.id,
                "status": WorkflowState.FAILED.value,
                "message": error_msg,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )
