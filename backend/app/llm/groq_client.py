"""Centralized Groq LLM client with dynamic model discovery, structured JSON, retries, and redaction."""

from __future__ import annotations

import hashlib
import json
import time
from typing import TypeVar

from dotenv import dotenv_values
from groq import (
    APIConnectionError,
    APIStatusError,
    AuthenticationError,
    Groq,
    RateLimitError,
)
from pydantic import BaseModel, ValidationError

from app.config import REPO_ROOT, get_settings
from app.schemas.system import GroqStatusResponse
from app.security.redaction import redact_secrets


T = TypeVar("T", bound=BaseModel)


class GroqClientService:
    """Centralized wrapper around the official Groq Python SDK."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._models_cache: tuple[float, list[str]] | None = None
        self._last_error: str | None = None
        self._response_cache: dict[str, str] = {}

    def _get_api_key(self) -> str | None:
        # Prefer project-local .env GROQ_API_KEY if populated so placeholder OS env vars don't shadow it
        env_path = REPO_ROOT / ".env"
        if env_path.exists():
            dotenv_key = (dotenv_values(env_path).get("GROQ_API_KEY") or "").strip()
            if dotenv_key:
                return dotenv_key
        key = self.settings.groq_api_key
        if key and key.strip():
            return key.strip()
        return None

    def _build_client(
        self, timeout_override: float | None = None, max_retries: int | None = None
    ) -> Groq | None:
        api_key = self._get_api_key()
        if not api_key:
            return None
        kwargs: dict[str, object] = {
            "api_key": api_key,
            "timeout": timeout_override or float(self.settings.groq_timeout_seconds),
        }
        if max_retries is not None:
            kwargs["max_retries"] = max_retries
        return Groq(**kwargs)

    def list_available_models(self, force_refresh: bool = False) -> list[str]:
        """Dynamically retrieve available chat models from Groq API."""
        now = time.time()
        if not force_refresh and self._models_cache is not None:
            ttl = 300 if self._models_cache[1] else 30
            if (now - self._models_cache[0]) < ttl:
                return self._models_cache[1]

        client = self._build_client(timeout_override=5.0, max_retries=0)
        if client is None:
            return []

        try:
            resp = client.models.list()
            models: list[str] = []
            for m in getattr(resp, "data", []) or []:
                mid = getattr(m, "id", None)
                if mid and not any(
                    skip in mid.lower()
                    for skip in ("whisper", "guard", "tts", "playai", "orpheus")
                ):
                    models.append(mid)
            models.sort()
            self._models_cache = (now, models)
            self._last_error = None
            return models
        except AuthenticationError:
            self._last_error = (
                "GROQ_API_KEY failed authentication (HTTP 401 Invalid API Key). "
                "Update GROQ_API_KEY in .env with a valid Groq key."
            )
            self._models_cache = (now, [])
            return []
        except APIConnectionError as exc:
            self._last_error = f"Groq API connection error: {type(exc).__name__}"
            self._models_cache = (now, self._models_cache[1] if self._models_cache else [])
            return self._models_cache[1]
        except Exception as exc:
            self._last_error = f"Groq model discovery failed: {type(exc).__name__}"
            self._models_cache = (now, self._models_cache[1] if self._models_cache else [])
            return self._models_cache[1]

    def resolve_models(
        self, preferred_model: str | None = None, fallback_override: str | None = None
    ) -> tuple[str | None, str | None, list[str]]:
        """Pick verified available primary and fallback models without hardcoding unverified IDs."""
        available = self.list_available_models()
        if not available:
            return None, None, []

        desired_primary = (
            preferred_model or self.settings.groq_default_model or ""
        ).strip()
        desired_fallback = (
            fallback_override or self.settings.groq_fallback_model or ""
        ).strip()

        priority_hints = ("qwen", "gpt-oss-120b", "gpt-oss", "llama-3.3", "llama-3.1", "llama", "mixtral", "gemma")

        def _pick_best(candidates: list[str]) -> str | None:
            for hint in priority_hints:
                for m in candidates:
                    if hint in m.lower():
                        return m
            return candidates[0] if candidates else None

        primary = desired_primary if desired_primary in available else _pick_best(available)

        fallback = desired_fallback if desired_fallback in available else None
        if fallback is None or fallback == primary:
            others = [m for m in available if m != primary]
            fallback = _pick_best(others)

        return primary, fallback, available

    def get_status(
        self,
        configured_default: str | None = None,
        configured_fallback: str | None = None,
    ) -> GroqStatusResponse:
        key_present = self._get_api_key() is not None
        if not key_present:
            return GroqStatusResponse(
                configured=False,
                api_key_present=False,
                available_models=[],
                selected_model="",
                fallback_model="",
                status_message="GROQ_API_KEY is not set. Deterministic investigation mode is active.",
            )

        primary, fallback, available = self.resolve_models(
            configured_default, configured_fallback
        )
        if not available:
            return GroqStatusResponse(
                configured=False,
                api_key_present=True,
                available_models=[],
                selected_model="",
                fallback_model="",
                status_message=self._last_error
                or "GROQ_API_KEY is present, but Groq model discovery failed or returned no models.",
            )

        return GroqStatusResponse(
            configured=True,
            api_key_present=True,
            available_models=available,
            selected_model=primary or "",
            fallback_model=fallback or "",
            status_message=f"Connected to Groq API ({len(available)} models discovered).",
        )

    def complete_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[T],
        preferred_model: str | None = None,
        fallback_model: str | None = None,
        use_cache: bool = True,
    ) -> tuple[T | None, dict[str, int | str | bool]]:
        """Invoke Groq with redacted inputs, bounded retries, fallback model, and Pydantic validation."""
        redacted_sys = redact_secrets(system_prompt)
        redacted_user = redact_secrets(user_prompt)

        primary, fallback, available = self.resolve_models(
            preferred_model, fallback_model
        )
        if not primary or not available:
            return None, {
                "used_llm": False,
                "reason": "Groq unavailable",
                "requests": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "duration_ms": 0,
                "model": "",
            }

        cache_key = hashlib.sha256(
            f"{primary}\n{response_schema.__name__}\n{redacted_sys}\n{redacted_user}".encode(
                "utf-8"
            )
        ).hexdigest()
        if use_cache and cache_key in self._response_cache:
            try:
                parsed = response_schema.model_validate_json(self._response_cache[cache_key])
                return parsed, {
                    "used_llm": True,
                    "cached": True,
                    "requests": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "duration_ms": 0,
                    "model": primary,
                }
            except ValidationError:
                pass

        client = self._build_client()
        if client is None:
            return None, {
                "used_llm": False,
                "reason": "Missing Groq client",
                "requests": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "duration_ms": 0,
                "model": "",
            }

        models_to_try = [m for m in (primary, fallback) if m]
        total_requests = 0
        prompt_tokens = 0
        completion_tokens = 0
        total_tokens = 0
        start = time.perf_counter()
        last_error = ""

        for model_id in models_to_try:
            for attempt in range(self.settings.groq_max_retries + 1):
                total_requests += 1
                try:
                    completion = client.chat.completions.create(
                        model=model_id,
                        temperature=0.1,
                        response_format={"type": "json_object"},
                        messages=[
                            {"role": "system", "content": redacted_sys},
                            {"role": "user", "content": redacted_user},
                        ],
                    )
                    usage = getattr(completion, "usage", None)
                    if usage is not None:
                        prompt_tokens += int(getattr(usage, "prompt_tokens", 0) or 0)
                        completion_tokens += int(
                            getattr(usage, "completion_tokens", 0) or 0
                        )
                        total_tokens += int(getattr(usage, "total_tokens", 0) or 0)

                    raw_content = (
                        completion.choices[0].message.content
                        if completion.choices
                        else ""
                    ) or "{}"
                    parsed = response_schema.model_validate_json(raw_content)
                    if use_cache:
                        self._response_cache[cache_key] = parsed.model_dump_json()

                    return parsed, {
                        "used_llm": True,
                        "cached": False,
                        "requests": total_requests,
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "total_tokens": total_tokens,
                        "duration_ms": int((time.perf_counter() - start) * 1000),
                        "model": model_id,
                    }
                except (RateLimitError, APIConnectionError) as exc:
                    last_error = redact_secrets(str(exc))
                    if attempt < self.settings.groq_max_retries:
                        time.sleep(min(2.0 * (attempt + 1), 5.0))
                        continue
                    break
                except (APIStatusError, ValidationError, json.JSONDecodeError) as exc:
                    last_error = redact_secrets(str(exc))
                    if attempt < self.settings.groq_max_retries:
                        time.sleep(0.5)
                        continue
                    break
                except Exception as exc:
                    last_error = redact_secrets(str(exc))
                    break

        return None, {
            "used_llm": False,
            "reason": last_error or "Groq structured completion failed",
            "requests": total_requests,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "duration_ms": int((time.perf_counter() - start) * 1000),
            "model": models_to_try[0] if models_to_try else "",
        }
