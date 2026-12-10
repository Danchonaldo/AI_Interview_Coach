"""Speech-to-text for voice answers: Groq Whisper, or a labelled mock.

The only place that talks to a speech model. Audio arrives as bytes, is sent to the provider and
is dropped when the request ends: it is never written to disk, the database or the log. The text
comes back to the candidate, who can edit it before submitting it as a normal answer.
"""
from __future__ import annotations

import logging
import os
import time
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field

from app.config import Settings, get_settings, is_placeholder_key
from app.llm import LLMBadOutputError, LLMConfigError, LLMError, map_openai_sdk_error

log = logging.getLogger("interview_coach.stt")

AUDIO_MAX_SECONDS = 120  # the client stops recording here; longer audio is refused (413)
AUDIO_MAX_BYTES = 10 * 1024 * 1024  # well under Groq's 25 MB free-plan file limit
AUDIO_MIN_BYTES = 200  # anything smaller is an empty recording, not worth a billed call
PROMPT_MAX_CHARS = 500  # Whisper's prompt is limited to 224 tokens

# MIME type (without codec parameters) -> file extension Groq recognises.
AUDIO_TYPES = {
    "audio/webm": "webm", "video/webm": "webm", "audio/ogg": "ogg", "audio/mpeg": "mp3",
    "audio/mp3": "mp3", "audio/mp4": "mp4", "audio/m4a": "m4a", "audio/x-m4a": "m4a",
    "audio/wav": "wav", "audio/x-wav": "wav", "audio/wave": "wav", "audio/flac": "flac",
}

# Whisper invents text in silence ("Thank you.", "Продолжение следует..."), and it is confident
# about it: measured on Groq, silence gave no_speech_prob 0.70 with avg_logprob -0.27..-0.71, while
# real answers gave 0.0015-0.006. So the no-speech probability alone decides (Whisper's long-form
# rule also requires avg_logprob < -1, which let these through).
NO_SPEECH_PROB = 0.6


class Transcript(BaseModel):
    text: str
    language: Literal["en", "ru"]
    duration_seconds: float | None = Field(default=None, ge=0)


class Transcriber(Protocol):
    name: str
    is_mock: bool

    def transcribe(self, audio: bytes, filename: str, content_type: str, language: str,
                   prompt: str | None = None) -> Transcript: ...


def speech_segments_text(data: dict[str, Any]) -> str:
    """Text of a verbose_json transcription without the segments Whisper marks as non-speech."""
    segments = data.get("segments")
    if not isinstance(segments, list) or not segments:
        return str(data.get("text") or "").strip()
    kept = []
    for seg in segments:
        try:
            silent = float(seg.get("no_speech_prob", 0)) > NO_SPEECH_PROB
        except (TypeError, ValueError):
            silent = False
        if not silent:
            kept.append(str(seg.get("text") or "").strip())
    return " ".join(t for t in kept if t).strip()


class GroqTranscriber:
    """Groq Whisper via the OpenAI-compatible `/audio/transcriptions` endpoint."""

    name = "groq"
    is_mock = False

    def __init__(self, settings: Settings, http_client: Any = None):
        key = os.getenv("GROQ_API_KEY")
        if is_placeholder_key(key):
            raise LLMConfigError("GROQ_API_KEY is not set (or still the .env.example placeholder)")
        import openai

        self._openai = openai
        self._client = openai.OpenAI(
            api_key=key, base_url=settings.groq_base_url, timeout=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries, http_client=http_client,
        )
        self.model = settings.groq_stt_model

    def transcribe(self, audio, filename, content_type, language, prompt=None):
        kwargs: dict[str, Any] = {
            "model": self.model,
            "file": (filename, audio, content_type),
            "language": language,  # ISO-639-1; improves accuracy and latency
            "response_format": "verbose_json",  # duration + per-segment no-speech probability
            "temperature": 0,
        }
        if prompt:
            kwargs["prompt"] = prompt[:PROMPT_MAX_CHARS]
        started = time.perf_counter()
        try:
            raw = self._client.audio.transcriptions.with_raw_response.create(**kwargs)
            data = raw.http_response.json()
        except self._openai.OpenAIError as e:
            err = map_openai_sdk_error("groq-stt", e, self._openai)
            log.warning("groq stt call failed: %s", err)
            raise err from e
        except ValueError as e:  # body was not JSON
            raise LLMBadOutputError("groq-stt: response was not JSON") from e
        if not isinstance(data, dict):
            raise LLMBadOutputError("groq-stt: unexpected response shape")
        # Audio size, duration and limits only; never the audio or the text.
        log.info(
            "groq stt ok: model=%s bytes=%d audio=%ss %.2fs %s", self.model, len(audio), data.get("duration"),
            time.perf_counter() - started,
            {k: v for k, v in raw.headers.items() if k.lower().startswith("x-ratelimit-")},
        )
        try:
            duration = float(data["duration"]) if data.get("duration") is not None else None
        except (TypeError, ValueError):
            duration = None
        return Transcript(text=speech_segments_text(data), language=language, duration_seconds=duration)


class MockTranscriber:
    """Offline stand-in. NOT speech recognition: returns a labelled placeholder sentence."""

    name = "mock"
    is_mock = True

    def transcribe(self, audio, filename, content_type, language, prompt=None):
        text = {
            "en": "[MOCK transcription] No speech recognition ran. Replace this with what you said.",
            "ru": "[MOCK распознавание] Речь не распознавалась. Замените этот текст тем, что вы сказали.",
        }[language]
        return Transcript(text=text, language=language, duration_seconds=None)


def get_transcriber(name: str | None = None) -> Transcriber:
    s = get_settings()
    name = (name or s.stt_provider).lower()
    if name == "mock":
        return MockTranscriber()
    if name == "groq":
        return GroqTranscriber(s)
    raise LLMConfigError(f"unknown STT_PROVIDER '{name}' (use groq or mock)")


__all__ = [
    "AUDIO_MAX_BYTES", "AUDIO_MAX_SECONDS", "AUDIO_MIN_BYTES", "AUDIO_TYPES", "GroqTranscriber", "LLMError",
    "MockTranscriber", "Transcriber", "Transcript", "get_transcriber", "speech_segments_text",
]
