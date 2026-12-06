"""Application configuration and runtime settings."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


REPO_ROOT = Path(__file__).resolve().parents[2]
POLICY_PATH = REPO_ROOT / "sandbox" / "execution_policy.json"


class Settings(BaseSettings):
    """Central application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Groq API
    groq_api_key: str | None = Field(default=None, alias="GROQ_API_KEY")
    groq_default_model: str = Field(default="", alias="GROQ_DEFAULT_MODEL")
    groq_fallback_model: str = Field(default="", alias="GROQ_FALLBACK_MODEL")
    groq_timeout_seconds: int = Field(default=45, alias="GROQ_TIMEOUT_SECONDS")
    groq_max_retries: int = Field(default=2, alias="GROQ_MAX_RETRIES")

    # Server
    rewind_host: str = Field(default="127.0.0.1", alias="REWIND_HOST")
    rewind_port: int = Field(default=8000, alias="REWIND_PORT")
    rewind_frontend_origin: str = Field(
        default="http://localhost:5173", alias="REWIND_FRONTEND_ORIGIN"
    )

    # Storage & runtime
    rewind_runtime_dir: str = Field(default="runtime", alias="REWIND_RUNTIME_DIR")
    rewind_database_url: str = Field(default="", alias="REWIND_DATABASE_URL")

    # Sandbox
    rewind_docker_image: str = Field(
        default="rewind-ai-sandbox:latest", alias="REWIND_DOCKER_IMAGE"
    )
    rewind_sandbox_timeout_seconds: int = Field(
        default=60, alias="REWIND_SANDBOX_TIMEOUT_SECONDS"
    )
    rewind_sandbox_memory_limit: str = Field(
        default="512m", alias="REWIND_SANDBOX_MEMORY_LIMIT"
    )
    rewind_sandbox_cpu_quota: int = Field(
        default=50000, alias="REWIND_SANDBOX_CPU_QUOTA"
    )
    rewind_sandbox_max_output_bytes: int = Field(
        default=262144, alias="REWIND_SANDBOX_MAX_OUTPUT_BYTES"
    )
    rewind_max_parallel_candidates: int = Field(
        default=2, alias="REWIND_MAX_PARALLEL_CANDIDATES"
    )
    rewind_max_recovery_attempts: int = Field(
        default=4, alias="REWIND_MAX_RECOVERY_ATTEMPTS"
    )
    rewind_allow_sandbox_network: bool = Field(
        default=False, alias="REWIND_ALLOW_SANDBOX_NETWORK"
    )

    # Privacy & retention
    rewind_redact_secrets: bool = Field(default=True, alias="REWIND_REDACT_SECRETS")
    rewind_retention_days: int = Field(default=30, alias="REWIND_RETENTION_DAYS")

    @property
    def runtime_path(self) -> Path:
        raw = Path(self.rewind_runtime_dir)
        path = raw if raw.is_absolute() else (REPO_ROOT / raw)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def projects_dir(self) -> Path:
        p = self.runtime_path / "projects"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def workspaces_dir(self) -> Path:
        p = self.runtime_path / "workspaces"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def backups_dir(self) -> Path:
        p = self.runtime_path / "backups"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def database_url(self) -> str:
        if self.rewind_database_url:
            if self.rewind_database_url.startswith("sqlite:///") and not Path(
                self.rewind_database_url.replace("sqlite:///", "", 1)
            ).is_absolute():
                rel = self.rewind_database_url.replace("sqlite:///", "", 1)
                return f"sqlite:///{(REPO_ROOT / rel).as_posix()}"
            return self.rewind_database_url
        db_file = self.runtime_path / "rewind_ai.db"
        return f"sqlite:///{db_file.as_posix()}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()


@lru_cache(maxsize=1)
def load_execution_policy() -> dict[str, Any]:
    """Load sandbox execution policy JSON."""
    if not POLICY_PATH.exists():
        return {}
    return json.loads(POLICY_PATH.read_text(encoding="utf-8"))
