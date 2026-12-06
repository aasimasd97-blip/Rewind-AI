"""Pydantic schemas for projects and project intelligence."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ProjectImportLocalRequest(BaseModel):
    directory_path: str = Field(..., min_length=1, description="Absolute local directory path")
    name: str | None = Field(default=None, description="Optional display name")


class ProjectImportGitRequest(BaseModel):
    repo_url: str = Field(..., min_length=5, description="Git repository URL (https://...)")
    branch: str | None = Field(default=None, description="Optional branch name")
    authorized: bool = Field(
        default=False,
        description="Explicit user authorization required before cloning external repository",
    )
    name: str | None = None


class DependencyItem(BaseModel):
    name: str
    specifier: str = ""
    source: str = "requirements.txt"
    pinned: bool = False


class GitCommitSummary(BaseModel):
    sha: str
    short_sha: str
    author: str
    message: str
    committed_at: str
    files_changed: list[str] = Field(default_factory=list)


class FileNode(BaseModel):
    path: str
    name: str
    is_dir: bool
    size_bytes: int = 0
    sha256: str | None = None
    children: list[FileNode] = Field(default_factory=list)


class GraphNode(BaseModel):
    id: str
    label: str
    node_type: str  # "module" | "external" | "entry" | "test"
    file_path: str | None = None


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    relation: str = "imports"


class DependencyGraphResponse(BaseModel):
    project_id: str
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    circular_dependencies: list[list[str]] = Field(default_factory=list)


class ProjectIntelligenceReport(BaseModel):
    project_name: str
    project_type: str
    detected_framework: str
    programming_language: str
    entry_point: str | None = None
    suggested_commands: list[str] = Field(default_factory=list)
    dependency_inventory: list[DependencyItem] = Field(default_factory=list)
    test_inventory: list[str] = Field(default_factory=list)
    config_files: list[str] = Field(default_factory=list)
    env_templates: list[str] = Field(default_factory=list)
    excluded_items_count: int = 0
    excluded_secrets_count: int = 0
    health_observations: list[str] = Field(default_factory=list)
    git_available: bool = False
    git_branch: str | None = None
    git_dirty: bool = False
    git_status_files: list[str] = Field(default_factory=list)
    recent_commits: list[GitCommitSummary] = Field(default_factory=list)
    file_count: int = 0
    python_file_count: int = 0
    syntax_errors: list[dict[str, Any]] = Field(default_factory=list)
    circular_imports: list[list[str]] = Field(default_factory=list)
    internal_dependency_graph: DependencyGraphResponse | None = None


class ProjectResponse(BaseModel):
    id: str
    name: str
    source_type: str
    source_path: str
    workspace_path: str
    language: str
    framework: str
    project_type: str
    entry_point: str | None
    snapshot_hash: str
    intelligence: ProjectIntelligenceReport
    created_at: datetime
    updated_at: datetime


class FileContentResponse(BaseModel):
    project_id: str
    relative_path: str
    content: str
    redacted: bool = False
    sha256: str
    size_bytes: int
