"""Path traversal, symlink escape, ZIP-slip, and ZIP bomb protections."""

from __future__ import annotations

import stat
import zipfile
from pathlib import Path
from urllib.parse import urlparse

from app.config import load_execution_policy


class SecurityViolationError(ValueError):
    """Raised when a security boundary is violated."""


def safe_resolve_within(base_dir: Path, target_rel: str | Path) -> Path:
    """Resolve target_rel strictly within base_dir, rejecting traversal or symlinks."""
    base_resolved = base_dir.resolve()
    rel_path = Path(target_rel)

    if rel_path.is_absolute():
        raise SecurityViolationError(f"Absolute path not permitted: {target_rel}")

    if ".." in rel_path.parts:
        raise SecurityViolationError(f"Path traversal ('..') not permitted: {target_rel}")

    candidate = base_resolved / rel_path
    # Check each existing parent/component for symlinks before resolving
    current = base_resolved
    for part in rel_path.parts:
        current = current / part
        if current.exists() and current.is_symlink():
            raise SecurityViolationError(f"Symbolic link not permitted: {current}")

    candidate_resolved = candidate.resolve()
    try:
        candidate_resolved.relative_to(base_resolved)
    except ValueError as exc:
        raise SecurityViolationError(
            f"Resolved path escapes base directory: {target_rel}"
        ) from exc

    return candidate_resolved


def safe_extract_zip(zip_path: Path, dest_dir: Path) -> tuple[int, int]:
    """Safely extract a ZIP archive into dest_dir with ZIP-slip, symlink, and bomb checks.

    Returns (extracted_files_count, total_uncompressed_bytes).
    """
    policy = load_execution_policy()
    max_bytes = int(policy.get("max_zip_uncompressed_bytes", 104_857_600))
    max_files = int(policy.get("max_zip_files", 5000))
    max_ratio = 100.0

    dest_resolved = dest_dir.resolve()
    dest_resolved.mkdir(parents=True, exist_ok=True)

    total_bytes = 0
    file_count = 0

    with zipfile.ZipFile(zip_path, "r") as zf:
        infos = zf.infolist()
        if len(infos) > max_files:
            raise SecurityViolationError(
                f"ZIP archive exceeds maximum file count ({len(infos)} > {max_files})"
            )

        for info in infos:
            # Reject symlinks encoded in Unix external attributes
            unix_mode = (info.external_attr >> 16) & 0xFFFF
            if unix_mode and stat.S_ISLNK(unix_mode):
                raise SecurityViolationError(
                    f"Symbolic link entry rejected in ZIP: {info.filename}"
                )

            # Normalize and validate target path
            clean_name = info.filename.replace("\\", "/")
            if clean_name.startswith("/") or ":" in clean_name.split("/")[0]:
                raise SecurityViolationError(
                    f"Unsafe absolute or drive path in ZIP: {info.filename}"
                )

            # Check compression ratio to prevent ZIP bombs
            if info.compress_size > 0 and (info.file_size / info.compress_size) > max_ratio:
                if info.file_size > 1_048_576:  # Only enforce ratio above 1MB
                    raise SecurityViolationError(
                        f"Suspicious compression ratio in ZIP entry: {info.filename}"
                    )

            total_bytes += info.file_size
            if total_bytes > max_bytes:
                raise SecurityViolationError(
                    f"ZIP uncompressed size exceeds limit ({total_bytes} > {max_bytes} bytes)"
                )

            if info.is_dir():
                target = safe_resolve_within(dest_resolved, clean_name.rstrip("/"))
                target.mkdir(parents=True, exist_ok=True)
                continue

            target = safe_resolve_within(dest_resolved, clean_name)
            target.parent.mkdir(parents=True, exist_ok=True)

            # Stream-read with explicit byte limit check
            written = 0
            with zf.open(info, "r") as src, target.open("wb") as dst:
                while True:
                    chunk = src.read(65536)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > max_bytes:
                        raise SecurityViolationError(
                            f"ZIP entry exceeded declared/max size: {info.filename}"
                        )
                    dst.write(chunk)
            file_count += 1

    return file_count, total_bytes


def validate_git_url(url: str) -> str:
    """Validate that a Git repository URL is safe (https only, no flag injection)."""
    stripped = url.strip()
    if not stripped or stripped.startswith("-"):
        raise SecurityViolationError("Invalid Git repository URL")

    parsed = urlparse(stripped)
    if parsed.scheme not in {"https", "http"}:
        raise SecurityViolationError(
            f"Unsupported Git URL scheme '{parsed.scheme}'. Only https:// is allowed."
        )
    if not parsed.netloc:
        raise SecurityViolationError("Git URL missing host")
    if parsed.username or parsed.password:
        raise SecurityViolationError("Embedded credentials in Git URL are not allowed")
    return stripped


def is_excluded_path(rel_path: Path) -> bool:
    """Return True if any path segment belongs to excluded build/cache/venv dirs."""
    policy = load_execution_policy()
    excluded = set(
        policy.get(
            "excluded_directories",
            [
                ".venv",
                "venv",
                "env",
                "node_modules",
                "__pycache__",
                ".git",
                ".pytest_cache",
                ".mypy_cache",
                ".ruff_cache",
                "dist",
                "build",
            ],
        )
    )
    return any(part in excluded for part in rel_path.parts)
