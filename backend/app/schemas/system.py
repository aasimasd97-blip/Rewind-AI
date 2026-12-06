"""Pydantic schemas for system configuration and operational statistics."""

from __future__ import annotations

from pydantic import BaseModel, Field


class DockerStatusResponse(BaseModel):
    available: bool
    daemon_running: bool
    image_present: bool
    image_name: str
    message: str
    setup_guide: list[str] = Field(default_factory=list)


class GroqStatusResponse(BaseModel):
    configured: bool
    api_key_present: bool
    available_models: list[str] = Field(default_factory=list)
    selected_model: str
    fallback_model: str
    status_message: str


class SystemHealthResponse(BaseModel):
    status: str
    version: str
    python_version: str
    git_available: bool
    docker: DockerStatusResponse
    groq: GroqStatusResponse
    read_only_mode: bool


class SettingsResponse(BaseModel):
    groq_default_model: str
    groq_fallback_model: str
    sandbox_timeout_seconds: int
    sandbox_memory_limit: str
    sandbox_cpu_quota: int
    max_recovery_attempts: int
    max_parallel_candidates: int
    allow_sandbox_network: bool
    redact_secrets: bool
    retention_days: int


class SettingsUpdateRequest(BaseModel):
    groq_default_model: str | None = None
    groq_fallback_model: str | None = None
    sandbox_timeout_seconds: int | None = Field(default=None, ge=5, le=300)
    sandbox_memory_limit: str | None = None
    sandbox_cpu_quota: int | None = Field(default=None, ge=10000, le=200000)
    max_recovery_attempts: int | None = Field(default=None, ge=1, le=10)
    max_parallel_candidates: int | None = Field(default=None, ge=1, le=4)
    allow_sandbox_network: bool | None = None
    redact_secrets: bool | None = None
    retention_days: int | None = Field(default=None, ge=1, le=365)


class OperationalStatsResponse(BaseModel):
    total_projects: int
    total_investigations: int
    verified_recoveries: int
    failed_recoveries: int
    rolled_back_recoveries: int
    active_investigations: int
    avg_investigation_duration_ms: float
    avg_reproduction_duration_ms: float
    total_llm_requests: int
    total_llm_tokens: int
    memory_entries_count: int
