"""Execution policy validation for commands and typed recovery actions."""

from __future__ import annotations

import shlex
from dataclasses import dataclass
from pathlib import Path

from app.config import load_execution_policy
from app.schemas.recovery import TypedRecoveryAction
from app.security.path_guard import SecurityViolationError, safe_resolve_within
from app.security.redaction import is_secret_file


@dataclass
class CommandValidationResult:
    decision: str  # "SAFE" | "REQUIRES_APPROVAL" | "REJECTED"
    reason: str
    argv: list[str]


def validate_command(command: str, approved: bool = False) -> CommandValidationResult:
    """Validate a command string against sandbox/execution_policy.json."""
    cmd = (command or "").strip()
    if not cmd:
        return CommandValidationResult("REJECTED", "Empty command", [])

    policy = load_execution_policy()

    # Check forbidden substrings
    lowered = cmd.lower()
    for pat in policy.get("forbidden_patterns", []):
        if pat.lower() in lowered:
            return CommandValidationResult(
                "REJECTED", f"Forbidden command pattern detected: {pat}", []
            )

    # Reject shell metacharacters that allow chaining or redirection
    for meta in policy.get("forbidden_shell_metacharacters", []):
        if meta in cmd:
            return CommandValidationResult(
                "REJECTED",
                f"Shell metacharacter '{meta}' is not allowed in sandbox commands",
                [],
            )

    try:
        argv = shlex.split(cmd, posix=True)
    except ValueError as exc:
        return CommandValidationResult("REJECTED", f"Malformed command syntax: {exc}", [])

    if not argv:
        return CommandValidationResult("REJECTED", "Empty parsed command", [])

    # Check if command requires explicit approval (e.g. pip install)
    for prefix in policy.get("requires_explicit_approval_prefixes", []):
        if lowered.startswith(prefix.lower()):
            if approved:
                return CommandValidationResult(
                    "SAFE", f"Explicitly approved command matching '{prefix}'", argv
                )
            return CommandValidationResult(
                "REQUIRES_APPROVAL",
                f"Command '{prefix}' requires explicit user approval",
                argv,
            )

    # Check safe command prefixes
    for prefix in policy.get("safe_command_prefixes", []):
        if lowered.startswith(prefix.lower()):
            return CommandValidationResult("SAFE", "Matches safe execution policy", argv)

    if approved:
        return CommandValidationResult(
            "SAFE", "Explicitly approved custom command within sandbox policy", argv
        )

    return CommandValidationResult(
        "REQUIRES_APPROVAL",
        "Command is outside predefined safe command prefixes and requires approval",
        argv,
    )


def validate_recovery_action(
    action: TypedRecoveryAction, project_root: Path
) -> TypedRecoveryAction:
    """Validate a typed recovery action before applying it to a snapshot."""
    policy = load_execution_policy()
    allowed_types = set(policy.get("allowed_recovery_action_types", []))
    if allowed_types and action.action_type.value not in allowed_types:
        raise SecurityViolationError(
            f"Unsupported recovery action type: {action.action_type.value}"
        )

    rel = Path(action.target_file)
    if ".git" in rel.parts:
        raise SecurityViolationError("Modifications inside .git are forbidden")

    resolved = safe_resolve_within(project_root, rel)
    if is_secret_file(resolved):
        raise SecurityViolationError(
            f"Refusing to modify secret file '{action.target_file}'"
        )

    # Check content payload does not contain obvious shell escape attempts
    if action.package_name:
        pkg = action.package_name.strip()
        if any(ch in pkg for ch in [";", "&", "|", "`", "$", " ", "\n"]):
            raise SecurityViolationError(
                f"Unsafe package name in action: {action.package_name}"
            )

    return action
