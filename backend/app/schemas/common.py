"""Shared enums and base types across Rewind AI."""

from __future__ import annotations

from enum import Enum


class WorkflowState(str, Enum):
    CREATED = "CREATED"
    IMPORTING = "IMPORTING"
    ANALYZING = "ANALYZING"
    REPRODUCING = "REPRODUCING"
    COLLECTING_EVIDENCE = "COLLECTING_EVIDENCE"
    INVESTIGATING = "INVESTIGATING"
    PLANNING = "PLANNING"
    TESTING_CANDIDATES = "TESTING_CANDIDATES"
    VERIFYING = "VERIFYING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPLYING = "APPLYING"
    POST_VERIFICATION = "POST_VERIFICATION"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    ROLLED_BACK = "ROLLED_BACK"


class VerificationStatus(str, Enum):
    VERIFIED = "Verified"
    PARTIALLY_VERIFIED = "Partially verified"
    FAILED = "Failed"
    TIMED_OUT = "Timed out"
    BLOCKED = "Blocked"
    NOT_REPRODUCIBLE = "Not reproducible"
    INSUFFICIENT = "Insufficient verification"


class CandidateExecutionStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    TIMED_OUT = "TIMED_OUT"
    CANCELLED = "CANCELLED"


class RecoveryActionType(str, Enum):
    ADD_DEPENDENCY = "add_dependency"
    MODIFY_DEPENDENCY_CONSTRAINT = "modify_dependency_constraint"
    CORRECT_IMPORT = "correct_import"
    CORRECT_INVALID_PATH = "correct_invalid_path"
    MODIFY_CONFIG_TEMPLATE = "modify_config_template"
    CORRECT_ENTRY_POINT = "correct_entry_point"
    REPAIR_SOURCE_DEFECT = "repair_source_defect"
    RESTORE_FILE_VERSION = "restore_file_version"
    REVERT_GIT_COMMIT = "revert_git_commit"
