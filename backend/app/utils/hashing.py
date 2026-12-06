"""SHA-256 file hashing and snapshot integrity helpers."""

from __future__ import annotations

import hashlib
from pathlib import Path

from app.security.path_guard import is_excluded_path
from app.security.redaction import is_secret_file


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest for a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def compute_project_snapshot_hashes(project_root: Path) -> tuple[str, dict[str, str]]:
    """Compute per-file SHA-256 hashes and overall deterministic snapshot digest.

    Excludes excluded directories (.venv, __pycache__, .git, etc.) and secret files.
    """
    file_hashes: dict[str, str] = {}
    root_resolved = project_root.resolve()

    for path in sorted(root_resolved.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(root_resolved)
        if is_excluded_path(rel) or is_secret_file(path):
            continue
        rel_posix = rel.as_posix()
        file_hashes[rel_posix] = sha256_file(path)

    master = hashlib.sha256()
    for rel_posix in sorted(file_hashes):
        master.update(rel_posix.encode("utf-8"))
        master.update(b":")
        master.update(file_hashes[rel_posix].encode("utf-8"))
        master.update(b"\n")

    return master.hexdigest(), file_hashes
