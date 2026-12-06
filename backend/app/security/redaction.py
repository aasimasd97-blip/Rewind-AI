"""Secret detection and credential redaction utilities."""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path

from app.config import load_execution_policy


_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Groq, OpenAI, GitHub, AWS, Google keys
    (re.compile(r"\bgsk_[A-Za-z0-9_-]{16,}\b"), "[REDACTED_GROQ_KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    # Bearer / JWT tokens
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{16,}"), r"\1[REDACTED_TOKEN]"),
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
        "[REDACTED_JWT]",
    ),
    # URLs with embedded credentials
    (re.compile(r"(https?://)([^:\s/@]+):([^@\s/]+)@"), r"\1[REDACTED_USER]:[REDACTED_PASS]@"),
    # Key-value assignments in code/env/logs
    (
        re.compile(
            r"(?im)^([A-Za-z0-9_]*(?:API_KEY|SECRET|PASSWORD|PASSWD|TOKEN|PRIVATE_KEY|ACCESS_KEY|AUTH_KEY)[A-Za-z0-9_]*\s*[:=]\s*)([^\s'\"#]+|\"[^\"]*\"|'[^']*')"
        ),
        r"\1[REDACTED]",
    ),
]


def redact_secrets(text: str) -> str:
    """Redact potential credentials, tokens, and secret assignments from text."""
    if not text:
        return text
    result = text
    for pattern, replacement in _SECRET_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


def is_secret_file(path: Path) -> bool:
    """Return True if path matches a secret file pattern (excluding templates)."""
    policy = load_execution_policy()
    allowed_templates = set(
        policy.get(
            "allowed_secret_template_names",
            [".env.example", ".env.template", ".env.sample"],
        )
    )
    name = path.name
    if name in allowed_templates:
        return False

    secret_patterns = policy.get(
        "secret_file_patterns",
        [
            ".env",
            ".env.*",
            "*.pem",
            "*.key",
            "*.p12",
            "*.pfx",
            "id_rsa",
            "id_ed25519",
            "credentials.json",
            "secrets.json",
            "secrets.yaml",
            "secrets.yml",
        ],
    )
    for pat in secret_patterns:
        if fnmatch.fnmatch(name.lower(), pat.lower()):
            return True
    return False
