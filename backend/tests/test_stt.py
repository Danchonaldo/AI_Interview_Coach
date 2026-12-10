"""Voice answers: POST /transcriptions, input_type on answers, Groq Whisper over a fake transport.

No network, no key, no quota: the real OpenAI SDK talks to httpx2.MockTransport.
"""
import logging
import sqlite3

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.llm import LLMConfigError, LLMRateLimitError, MockProvider
from app.main import create_app
from app.stt import AUDIO_MAX_BYTES, GroqTranscriber, MockTranscriber, get_transcriber, speech_segments_text

FAKE_KEY = "gsk_test_dummy_key_for_unit_tests"
AUDIO = b"\x1aE\xdf\xa3" + b"\x00" * 4000  # webm magic + filler: only bytes, never decoded here
SPOKEN = "I automated the weekly report with pandas and cut the time from two days to two hours."


def verbose(text=SPOKEN, duration=6.4, segments=None):
    return {"task": "transcribe", "language": "english", "duration": duration, "text": text,
            "segments": segments if segments is not None else [
                {"id": 0, "text": " " + text, "no_speech_prob": 0.01, "avg_logprob": -0.2}]}


class Upstream:
    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []

    def __call__(self, request):
        self.requests.append(request)
        r = self.replies.pop(0)
        return r if isinstance(r, httpx2.Response) else httpx2.Response(200, json=r)


@pytest.fixture
def groq_env(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", FAKE_KEY)
    monkeypatch.setenv("LLM_MAX_RETRIES", "0")
    monkeypatch.delenv("GROQ_STT_MODEL", raising=False)
    monkeypatch.delenv("GROQ_BASE_URL", raising=False)
    return monkeypatch


def groq(up):
    return GroqTranscriber(get_settings(), http_client=httpx2.Client(transport=httpx2.MockTransport(up)))


def app_with(db_url, transcriber):
    return TestClient(create_app(database_url=db_url, provider_factory=MockProvider,
                                 transcriber_factory=lambda: transcriber))


def post_audio(c, data=AUDIO, ctype="audio/webm;codecs=opus", language="en", **form):
    return c.post("/transcriptions", files={"file": ("blob", data, ctype)}, data={"language": language, **form})


def counts(db_url):
    con = sqlite3.connect(db_url.removeprefix("sqlite:///"))
    try:
        return {t: con.execute(f"select count(*) from {t}").fetchone()[0]
                for t in ("resume", "interviewsession", "question", "answer")}
    finally:
        con.close()


# ------------------------------------------------------------------ endpoint, mock provider
def test_mock_transcription_is_labelled(client):
    r = post_audio(client, language="ru")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["is_mock"] is True and body["provider"] == "mock" and body["language"] == "ru"
    assert body["text"].startswith("[MOCK")


@pytest.mark.parametrize("ctype,data,language,status,code", [
    ("text/plain", AUDIO, "en", 415, "UNSUPPORTED_MEDIA_TYPE"),
    ("audio/webm", b"", "en", 422, "EMPTY_AUDIO"),
    ("audio/webm", b"\x00" * 50, "en", 422, "EMPTY_AUDIO"),
    ("audio/webm", b"\x00" * (AUDIO_MAX_BYTES + 1), "en", 413, "FILE_TOO_LARGE"),
    ("audio/webm", AUDIO, "de", 422, "VALIDATION_ERROR"),
])
def test_bad_uploads_are_refused_before_any_provider_call(db_url, groq_env, ctype, data, language, status, code):
    up = Upstream()  # no replies: any call would fail the test
    with app_with(db_url, groq(up)) as c:
        r = post_audio(c, data=data, ctype=ctype, language=language)
    assert (r.status_code, r.json()["code"]) == (status, code)
    assert up.requests == []


@pytest.mark.parametrize("ctype", ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4", "audio/wav",
                                   "audio/mpeg", "audio/x-m4a"])
def test_browser_recording_formats_are_accepted(client, ctype):
    assert post_audio(client, ctype=ctype).status_code == 200


def test_audio_is_not_stored_or_logged(db_url, groq_env, caplog):
    up = Upstream(verbose())
    with app_with(db_url, groq(up)) as c:
        before = counts(db_url)
        with caplog.at_level(logging.DEBUG):
            r = post_audio(c)
        assert r.status_code == 200
        assert counts(db_url) == before  # nothing written to the database
    assert SPOKEN not in caplog.text  # recognised text is not logged either
    assert "groq stt ok" in caplog.text  # only sizes, duration and rate-limit headers


# ------------------------------------------------------------------ Groq Whisper over the real SDK
def test_groq_request_shape(db_url, groq_env, client):
    s = client.post("/sessions", json={"role": "data_analyst", "language": "en", "level": "intern",
                                       "num_questions": 6}).json()
    q = s["questions"][0]
    up = Upstream(verbose())
    with app_with(db_url, groq(up)) as c:
        r = post_audio(c, question_id=str(q["id"]))
    assert r.status_code == 200, r.text
    assert r.json() == {"text": SPOKEN, "language": "en", "duration_seconds": 6.4, "provider": "groq",
                        "is_mock": False}
    req = up.requests[0]
    assert req.url.path.endswith("/audio/transcriptions")
    body = req.content.decode("latin-1")
    for field, value in [("model", "whisper-large-v3"), ("language", "en"),
                         ("response_format", "verbose_json"), ("temperature", "0"), ("prompt", q["text"])]:
        assert f'name="{field}"\r\n\r\n{value}\r\n' in body, field
    assert 'filename="answer.webm"' in body and "Content-Type: audio/webm" in body


def test_model_is_configurable(groq_env):
    groq_env.setenv("GROQ_STT_MODEL", "whisper-large-v3-turbo")
    up = Upstream(verbose())
    groq(up).transcribe(AUDIO, "answer.webm", "audio/webm", "ru")
    assert 'name="model"\r\n\r\nwhisper-large-v3-turbo\r\n' in up.requests[0].content.decode("latin-1")


def test_silence_hallucinations_are_dropped():
    # values measured on Groq whisper-large-v3: silence vs real speech
    data = verbose(text="Real words. Thank you.", segments=[
        {"text": " Real words.", "no_speech_prob": 0.0061, "avg_logprob": -0.199},
        {"text": " Thank you.", "no_speech_prob": 0.7007, "avg_logprob": -0.708},
    ])
    assert speech_segments_text(data) == "Real words."
    data["segments"][1]["no_speech_prob"] = 0.4  # unsure segments are kept: the user can edit them
    assert speech_segments_text(data) == "Real words. Thank you."
    assert speech_segments_text({"text": " plain "}) == "plain"
    assert speech_segments_text({"text": "x", "segments": [{"text": "y", "no_speech_prob": "bad"}]}) == "y"


def test_only_silence_gives_no_speech(db_url, groq_env):
    up = Upstream(verbose(text="Продолжение следует...", segments=[
        {"text": "Продолжение следует...", "no_speech_prob": 0.7007, "avg_logprob": -0.269}]))
    with app_with(db_url, groq(up)) as c:
        r = post_audio(c, language="ru")
    assert (r.status_code, r.json()["code"]) == (422, "NO_SPEECH")


def test_too_long_audio_is_refused(db_url, groq_env):
    with app_with(db_url, groq(Upstream(verbose(duration=180.0)))) as c:
        r = post_audio(c)
    assert (r.status_code, r.json()["code"]) == (413, "AUDIO_TOO_LONG")


def test_rate_limit_reaches_the_client_with_retry_after(db_url, groq_env):
    up = Upstream(httpx2.Response(429, headers={"retry-after": "42"}, json={"error": {
        "message": "Rate limit reached for model whisper in organization org_SECRET (ASH)",
        "code": "rate_limit_exceeded"}}))
    with pytest.raises(LLMRateLimitError):
        groq(Upstream(*up.replies)).transcribe(AUDIO, "a.webm", "audio/webm", "en")
    with app_with(db_url, groq(up)) as c:
        r = post_audio(c)
    assert r.status_code == 429 and r.headers["retry-after"] == "42"
    assert r.json()["code"] == "AI_RATE_LIMITED" and r.json()["retry_after_seconds"] == 42
    assert "org_SECRET" not in r.text


@pytest.mark.parametrize("status,code", [(401, "AI_NOT_CONFIGURED"), (500, "AI_UPSTREAM_ERROR")])
def test_provider_errors_map_to_codes(db_url, groq_env, status, code):
    with app_with(db_url, groq(Upstream(httpx2.Response(status, json={"error": {"message": "x"}})))) as c:
        r = post_audio(c)
    assert r.json()["code"] == code


def test_missing_key_means_not_ready(db_url, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "your-groq-key-here")
    monkeypatch.setenv("STT_PROVIDER", "groq")
    with pytest.raises(LLMConfigError):
        get_transcriber("groq")
    with TestClient(create_app(database_url=db_url, provider_factory=MockProvider,
                               transcriber_factory=get_transcriber)) as c:
        h = c.get("/health").json()
        assert (h["stt_provider"], h["stt_ready"]) == ("groq", False)
        assert post_audio(c).json()["code"] == "AI_NOT_CONFIGURED"


def test_health_and_meta_describe_voice(client):
    h = client.get("/health").json()
    assert (h["stt_provider"], h["stt_ready"], h["stt_is_mock"]) == ("mock", True, True)
    limits = client.get("/meta").json()["limits"]
    assert limits["audio_max_seconds"] == 120 and limits["audio_max_mb"] == 10


def test_stt_provider_defaults_follow_llm_provider(monkeypatch):
    monkeypatch.delenv("STT_PROVIDER", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    assert get_settings().stt_provider == "groq"
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    assert get_settings().stt_provider == "mock"
    monkeypatch.setenv("STT_PROVIDER", "groq")
    assert get_settings().stt_provider == "groq"
    assert isinstance(get_transcriber("mock"), MockTranscriber)


# ------------------------------------------------------------------ input_type on answers
def test_voice_answers_are_marked_and_typed_is_default(client):
    s = client.post("/sessions", json={"role": "data_analyst", "language": "en", "level": "intern",
                                       "num_questions": 6}).json()
    q1, q2 = s["questions"][0]["id"], s["questions"][1]["id"]
    r = client.post(f"/questions/{q1}/answers", json={"text": "I built a dashboard.", "input_type": "voice"})
    assert r.status_code == 201 and r.json()["input_type"] == "voice"
    assert client.post(f"/questions/{q2}/answers", json={"text": "Typed."}).json()["input_type"] == "text"
    # retrying in training with typed text replaces the type too
    assert client.post(f"/questions/{q1}/answers", json={"text": "Typed now."}).json()["input_type"] == "text"
    got = {q["id"]: q["answer"]["input_type"] for q in client.get(f"/sessions/{s['id']}").json()["questions"]
           if q["answer"]}
    assert got == {q1: "text", q2: "text"}
    bad = client.post(f"/questions/{q2}/answers", json={"text": "x", "input_type": "audio"})
    assert bad.status_code == 422
