"""Unified diff generation and deterministic typed-action patch application."""

from __future__ import annotations

import difflib
import re
from pathlib import Path

from git import Repo

from app.schemas.common import RecoveryActionType
from app.schemas.recovery import TypedRecoveryAction
from app.security.command_guard import validate_recovery_action
from app.security.path_guard import safe_resolve_within


def generate_unified_diff(
    before_files: dict[str, str], after_files: dict[str, str]
) -> tuple[str, int, int]:
    """Generate a unified diff across all changed files.

    Returns (diff_text, changed_files_count, changed_lines_count).
    """
    all_paths = sorted(set(before_files) | set(after_files))
    diff_chunks: list[str] = []
    changed_files = 0
    changed_lines = 0

    for rel in all_paths:
        old_text = before_files.get(rel, "")
        new_text = after_files.get(rel, "")
        if old_text == new_text:
            continue
        changed_files += 1
        old_lines = old_text.splitlines(keepends=True)
        new_lines = new_text.splitlines(keepends=True)
        diff = list(
            difflib.unified_diff(
                old_lines,
                new_lines,
                fromfile=f"a/{rel}",
                tofile=f"b/{rel}",
                lineterm="",
            )
        )
        for line in diff:
            if (line.startswith("+") and not line.startswith("+++")) or (
                line.startswith("-") and not line.startswith("---")
            ):
                changed_lines += 1
        diff_chunks.append("\n".join(line.rstrip("\r\n") for line in diff))

    return "\n\n".join(diff_chunks), changed_files, changed_lines


def _update_requirement_line(content: str, package: str, version_spec: str | None) -> str:
    """Add or update a dependency line in requirements.txt."""
    lines = content.splitlines()
    pkg_lower = package.lower().replace("_", "-")
    new_spec = f"{package}{version_spec or ''}"
    updated = False
    out: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            out.append(line)
            continue
        name_part = re.split(r"[<>=!~;\s\[]", stripped, maxsplit=1)[0]
        if name_part.lower().replace("_", "-") == pkg_lower:
            out.append(new_spec)
            updated = True
        else:
            out.append(line)

    if not updated:
        out.append(new_spec)
    return "\n".join(out) + ("\n" if out else "")


def apply_typed_actions_to_workspace(
    workspace_root: Path, actions: list[TypedRecoveryAction]
) -> tuple[str, int, int, list[str]]:
    """Apply validated TypedRecoveryActions to workspace_root.

    Returns (unified_diff, changed_files_count, changed_lines_count, modified_rel_paths).
    """
    before_snapshots: dict[str, str] = {}
    after_snapshots: dict[str, str] = {}
    modified_paths: list[str] = []

    for action in actions:
        validated = validate_recovery_action(action, workspace_root)
        target = safe_resolve_within(workspace_root, validated.target_file)
        rel_posix = Path(validated.target_file).as_posix()

        if rel_posix not in before_snapshots:
            before_snapshots[rel_posix] = (
                target.read_text(encoding="utf-8", errors="replace")
                if target.exists()
                else ""
            )

        current_text = (
            target.read_text(encoding="utf-8", errors="replace")
            if target.exists()
            else ""
        )

        if validated.action_type in {
            RecoveryActionType.ADD_DEPENDENCY,
            RecoveryActionType.MODIFY_DEPENDENCY_CONSTRAINT,
        }:
            if validated.new_content is not None:
                updated_text = validated.new_content
            elif validated.package_name:
                updated_text = _update_requirement_line(
                    current_text, validated.package_name, validated.version_spec
                )
            elif validated.search_text is not None and validated.replace_text is not None:
                if validated.search_text not in current_text:
                    raise ValueError(
                        f"search_text not found in {validated.target_file}: {validated.search_text!r}"
                    )
                updated_text = current_text.replace(
                    validated.search_text, validated.replace_text, 1
                )
            else:
                raise ValueError(
                    "Dependency action requires package_name, new_content, or search/replace"
                )
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(updated_text, encoding="utf-8")

        elif validated.action_type == RecoveryActionType.RESTORE_FILE_VERSION:
            if validated.new_content is not None:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(validated.new_content, encoding="utf-8")
            elif validated.git_commit_sha:
                repo = Repo(workspace_root, search_parent_directories=False)
                blob = repo.commit(validated.git_commit_sha).tree / rel_posix
                data = blob.data_stream.read().decode("utf-8", errors="replace")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(data, encoding="utf-8")
            else:
                raise ValueError(
                    "restore_file_version requires new_content or git_commit_sha"
                )

        elif validated.action_type == RecoveryActionType.REVERT_GIT_COMMIT:
            if not validated.git_commit_sha:
                raise ValueError("revert_git_commit requires git_commit_sha")
            repo = Repo(workspace_root, search_parent_directories=False)
            commit = repo.commit(validated.git_commit_sha)
            parent = commit.parents[0] if commit.parents else None
            if parent is None:
                raise ValueError("Cannot revert root commit")
            try:
                blob = parent.tree / rel_posix
                data = blob.data_stream.read().decode("utf-8", errors="replace")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(data, encoding="utf-8")
            except KeyError as exc:
                raise ValueError(
                    f"File {rel_posix} did not exist in parent of {validated.git_commit_sha}"
                ) from exc

        else:
            # Source, import, path, config, entry point modifications
            if validated.search_text is not None and validated.replace_text is not None:
                if validated.search_text not in current_text:
                    raise ValueError(
                        f"Target snippet not found in {validated.target_file}"
                    )
                updated_text = current_text.replace(
                    validated.search_text, validated.replace_text, 1
                )
            elif validated.new_content is not None:
                updated_text = validated.new_content
            else:
                raise ValueError(
                    f"Action {validated.action_type.value} requires search_text/replace_text or new_content"
                )
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(updated_text, encoding="utf-8")

        after_snapshots[rel_posix] = target.read_text(encoding="utf-8", errors="replace")
        if rel_posix not in modified_paths:
            modified_paths.append(rel_posix)

    diff_text, changed_files, changed_lines = generate_unified_diff(
        before_snapshots, after_snapshots
    )
    return diff_text, changed_files, changed_lines, modified_paths
