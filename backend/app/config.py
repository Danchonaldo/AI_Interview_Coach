"""Runtime configuration, read from environment variables (optionally from backend/.env).

Secrets (API keys) are only ever read here, on the backend. They are never logged or
returned by the API.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent

# Load backend/.env if present. Real environment variables take precedence.
load_dotenv(BACKEND_DIR / ".env", override=False)


GROQ_DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
GROQ_DEFAULT_MODEL = "openai/gpt-oss-120b"
GROQ_DEFAULT_STT_MODEL = "whisper-large-v3"


@dataclass(frozen=True)
class Settings:
    database_url: str
    llm_provider: str
    anthropic_model: str
    openai_model: str
    groq_model: str
    groq_base_url: str
    groq_response_format: str  # "json_schema" (strict structured output) | "json_object"
    groq_reasoning_effort: str  # "low" | "medium" | "high" | "" (omit the parameter)
    groq_max_completion_tokens: int
    llm_timeout_seconds: float
    llm_max_retries: int  # SDK-level retries for connection errors, 408/409/429/5xx
    max_follow_ups: int  # adaptive follow-up questions allowed per new session (0-3)
    stt_provider: str  # speech-to-text: "groq" | "mock"
    groq_stt_model: str
    cors_origins: tuple[str, ...]


def is_placeholder_key(value: str | None) -> bool:
    """True for a missing key or an obvious placeholder such as `your-groq-key-here`.

    Only the shape is inspected; the value is never logged or returned.
    """
    v = (value or "").strip().lower()
    if not v:
        return True
    return v.startswith("<") or "your-" in v or "-key-here" in v or v in {"changeme", "xxx", "todo"}


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def get_settings() -> Settings:
    default_db = f"sqlite:///{(BACKEND_DIR / 'data' / 'interview_coach.db').as_posix()}"
    return Settings(
        database_url=os.getenv("DATABASE_URL", default_db),
        llm_provider=os.getenv("LLM_PROVIDER", "mock").strip().lower(),
        anthropic_model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5"),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        groq_model=os.getenv("GROQ_MODEL", GROQ_DEFAULT_MODEL).strip() or GROQ_DEFAULT_MODEL,
        groq_base_url=os.getenv("GROQ_BASE_URL", GROQ_DEFAULT_BASE_URL).strip() or GROQ_DEFAULT_BASE_URL,
        groq_response_format=os.getenv("GROQ_RESPONSE_FORMAT", "json_schema").strip().lower(),
        groq_reasoning_effort=os.getenv("GROQ_REASONING_EFFORT", "low").strip().lower(),
        groq_max_completion_tokens=_int_env("GROQ_MAX_COMPLETION_TOKENS", 4096),
        llm_timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "60")),
        llm_max_retries=_int_env("LLM_MAX_RETRIES", 1),
        max_follow_ups=max(0, min(3, _int_env("MAX_FOLLOW_UPS", 3))),
        # Speech defaults to Groq Whisper only when the LLM is Groq too; otherwise the labelled mock.
        stt_provider=os.getenv(
            "STT_PROVIDER", "groq" if os.getenv("LLM_PROVIDER", "mock").strip().lower() == "groq" else "mock"
        ).strip().lower(),
        groq_stt_model=os.getenv("GROQ_STT_MODEL", GROQ_DEFAULT_STT_MODEL).strip() or GROQ_DEFAULT_STT_MODEL,
        cors_origins=tuple(
            o.strip()
            for o in os.getenv(
                "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
            ).split(",")
            if o.strip()
        ),
    )
