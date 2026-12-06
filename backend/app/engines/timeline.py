"""Digital Failure Timeline and controlled Git regression investigation."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from git import InvalidGitRepositoryError, Repo

from app.engines.sandbox import SandboxExecutionEngine
from app.schemas.investigation import TimelineEvent
from app.schemas.project import ProjectIntelligenceReport


class DigitalTimelineEngine:
    """Constructs a chronological failure & recovery timeline and supports isolated Git bisect."""

    def __init__(self, sandbox: SandboxExecutionEngine | None = None) -> None:
        self.sandbox = sandbox or SandboxExecutionEngine()

    def build_initial_timeline(
        self, intelligence: ProjectIntelligenceReport
    ) -> list[TimelineEvent]:
        events: list[TimelineEvent] = []
        # Historical Git commits (oldest -> newest among recent commits)
        for commit in reversed(intelligence.recent_commits[:10]):
            events.append(
                TimelineEvent(
                    event_id=f"TL-{uuid.uuid4().hex[:8]}",
                    timestamp=commit.committed_at,
                    event_type="git_commit",
                    title=f"Commit {commit.short_sha}: {commit.message[:72]}",
                    description=(
                        f"Author: {commit.author} | Files: {', '.join(commit.files_changed[:6]) or 'none'}"
                    ),
                    metadata={
                        "sha": commit.sha,
                        "files_changed": commit.files_changed,
                    },
                )
            )
            # Highlight dependency or config changes
            dep_or_cfg = [
                f
                for f in commit.files_changed
                if "requirement" in f.lower()
                or f.endswith((".toml", ".json", ".yaml", ".yml", ".env.example"))
            ]
            if dep_or_cfg:
                events.append(
                    TimelineEvent(
                        event_id=f"TL-{uuid.uuid4().hex[:8]}",
                        timestamp=commit.committed_at,
                        event_type="config_or_dep_change",
                        title=f"Dependency/Config modified in {commit.short_sha}",
                        description=f"Modified files: {', '.join(dep_or_cfg)}",
                        metadata={"sha": commit.sha, "files": dep_or_cfg},
                    )
                )

        if intelligence.git_dirty and intelligence.git_status_files:
            events.append(
                TimelineEvent(
                    event_id=f"TL-{uuid.uuid4().hex[:8]}",
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    event_type="uncommitted_changes",
                    title="Uncommitted local modifications detected",
                    description=f"Modified/untracked: {', '.join(intelligence.git_status_files[:8])}",
                    metadata={"files": intelligence.git_status_files},
                )
            )
        return events

    def make_event(
        self,
        event_type: str,
        title: str,
        description: str,
        metadata: dict[str, Any] | None = None,
    ) -> TimelineEvent:
        return TimelineEvent(
            event_id=f"TL-{uuid.uuid4().hex[:8]}",
            timestamp=datetime.now(timezone.utc).isoformat(),
            event_type=event_type,
            title=title,
            description=description,
            metadata=metadata or {},
        )

    def investigate_git_regression(
        self,
        source_repo_path: Path,
        test_command: str,
        timeout_seconds: int = 30,
        max_commits: int = 8,
    ) -> dict[str, Any]:
        """Controlled binary-search regression check over recent Git commits inside isolated workspaces.

        Never modifies source_repo_path and never runs historical code on the host.
        """
        try:
            repo = Repo(source_repo_path, search_parent_directories=False)
        except (InvalidGitRepositoryError, Exception):
            return {
                "ran": False,
                "reason": "Project does not have a local Git repository.",
                "culprit_commit": None,
            }

        status = self.sandbox.get_docker_status()
        if not status.daemon_running or not status.image_present:
            return {
                "ran": False,
                "reason": "Git regression bisect requires Docker sandbox execution.",
                "culprit_commit": None,
            }

        commits = list(repo.iter_commits(max_count=max_commits))
        if len(commits) < 2:
            return {
                "ran": False,
                "reason": "Fewer than 2 commits available for regression search.",
                "culprit_commit": None,
            }

        # Commits are newest -> oldest; reverse to oldest -> newest for binary search
        ordered = list(reversed(commits))

        def _check_commit(commit) -> bool:
            ws = self.sandbox.create_isolated_workspace(source_repo_path, label="bisect")
            try:
                # Materialize commit tree safely inside isolated workspace
                for item in list(ws.rglob("*")):
                    if item.is_file() and ".git" not in item.parts:
                        item.unlink(missing_ok=True)
                for blob in commit.tree.traverse():
                    if getattr(blob, "type", None) == "blob":
                        rel = Path(blob.path)
                        if ".." in rel.parts or rel.is_absolute():
                            continue
                        dest = ws / rel
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(blob.data_stream.read())

                res = self.sandbox.run_in_sandbox(
                    workspace_dir=ws,
                    command=test_command,
                    timeout_seconds=timeout_seconds,
                )
                return res.exit_code == 0
            finally:
                self.sandbox.cleanup_workspace(ws)

        # Verify oldest commit passes and newest fails
        if not _check_commit(ordered[0]):
            return {
                "ran": True,
                "reason": f"Oldest inspected commit {ordered[0].hexsha[:8]} already fails.",
                "culprit_commit": None,
            }
        if _check_commit(ordered[-1]):
            return {
                "ran": True,
                "reason": "Latest commit passes the test command; no regression found.",
                "culprit_commit": None,
            }

        lo, hi = 0, len(ordered) - 1
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if _check_commit(ordered[mid]):
                lo = mid
            else:
                hi = mid

        culprit = ordered[hi]
        return {
            "ran": True,
            "reason": "Identified first failing commit via isolated binary search.",
            "culprit_commit": {
                "sha": culprit.hexsha,
                "short_sha": culprit.hexsha[:8],
                "author": str(culprit.author.name or "unknown"),
                "message": culprit.message.strip().splitlines()[0],
                "committed_at": culprit.committed_datetime.isoformat(),
                "files_changed": list(culprit.stats.files.keys())[:20],
            },
        }
