"""Groq provider tests.

The real OpenAI SDK is used with an in-memory HTTP transport (httpx2.MockTransport), so request
parameters are checked against the installed SDK's signature (the class of bug that broke the
Anthropic provider) without network access, keys or quota.
"""
import json

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings, is_placeholder_key
from app.llm import (
    GroqProvider,
    LLMBadOutputError,
    LLMConfigError,
    LLMError,
    LLMRateLimitError,
    LLMTimeoutError,
    get_provider,
)
from app.main import create_app

FAKE_KEY = "gsk_test_dummy_key_for_unit_tests"
VALID_EVAL = {
    "relevance": 4, "structure": 3, "specificity": 2,
    "feedback": "Clear example.", "improved_answer": "Situation: ...", "top_fix": "Add a number.",
    "follow_up": "",  # v2 field: strict schema requires every property
}
QUESTIONS_RU = {"questions": [
    {"category": c, "text": f"Вопрос номер {i}: расскажите подробнее о вашем опыте?"}
    for i, c in enumerate(["behavioral", "technical", "situational", "technical", "behavioral", "motivation", "technical", "situational"])
]}


def completion(content, finish_reason="stop"):
    return {
        "id": "chatcmpl-test", "object": "chat.completion", "created": 0, "model": "openai/gpt-oss-120b",
        "choices": [{"index": 0, "finish_reason": finish_reason,
                     "message": {"role": "assistant", "content": content}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }


class Upstream:
    """Scripted fake of the Groq HTTP API: each item is a dict (200 JSON body) or an httpx2.Response
    or an exception to raise."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        if isinstance(r, httpx2.Response):
            return r
        return httpx2.Response(200, json=r)

    def body(self, i=0):
        return json.loads(self.requests[i].content)


@pytest.fixture
def groq_env(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", FAKE_KEY)
    monkeypatch.setenv("LLM_MAX_RETRIES", "0")  # SDK retries would sleep; our own logic is tested
    for k in ("GROQ_MODEL", "GROQ_BASE_URL", "GROQ_RESPONSE_FORMAT", "GROQ_REASONING_EFFORT",
              "GROQ_MAX_COMPLETION_TOKENS"):
        monkeypatch.delenv(k, raising=False)
    return monkeypatch


def make(upstream):
    return GroqProvider(get_settings(), http_client=httpx2.Client(transport=httpx2.MockTransport(upstream)))


# ------------------------------------------------------------------ request shape and parsing
def test_evaluate_sends_expected_request_and_parses(groq_env):
    up = Upstream(completion(json.dumps(VALID_EVAL)))
    ev = make(up).evaluate_answer("data_analyst", "en", "intern", "Q?", "I built a dashboard.")
    assert ev.relevance == 4 and ev.top_fix == "Add a number."

    req = up.requests[0]
    assert str(req.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert req.headers["authorization"] == f"Bearer {FAKE_KEY}"
    body = up.body()
    assert body["model"] == "openai/gpt-oss-120b"
    assert body["temperature"] == 0 and body["max_completion_tokens"] == 4096
    assert body["reasoning_effort"] == "low"
    rf = body["response_format"]
    assert rf["type"] == "json_schema" and rf["json_schema"]["strict"] is True
    assert rf["json_schema"]["name"] == "Evaluation"
    assert rf["json_schema"]["schema"]["additionalProperties"] is False
    assert set(rf["json_schema"]["schema"]["required"]) == set(VALID_EVAL)
    assert body["messages"][0]["role"] == "system"
    assert "<<<ANSWER\nI built a dashboard.\nANSWER>>>" in body["messages"][1]["content"]


def test_generate_questions_russian_and_trim(groq_env):
    up = Upstream(completion(json.dumps(QUESTIONS_RU, ensure_ascii=False)))
    qs = make(up).generate_questions("python_developer", "ru", "junior", 6)
    assert len(qs.questions) == 6 and qs.questions[0].text.startswith("Вопрос")
    assert "Write the questions in: Russian" in up.body()["messages"][1]["content"]
    assert up.body()["response_format"]["json_schema"]["name"] == "QuestionSet"


def test_config_overrides_model_json_object_and_no_reasoning(groq_env):
    groq_env.setenv("GROQ_MODEL", "openai/gpt-oss-20b")
    groq_env.setenv("GROQ_RESPONSE_FORMAT", "json_object")
    groq_env.setenv("GROQ_REASONING_EFFORT", "")
    up = Upstream(completion(json.dumps(VALID_EVAL)))
    make(up).evaluate_answer("data_analyst", "en", "intern", "Q?", "A")
    body = up.body()
    assert body["model"] == "openai/gpt-oss-20b"
    assert body["response_format"] == {"type": "json_object"}
    assert "reasoning_effort" not in body


def test_usage_and_ratelimit_headers_are_recorded(groq_env):
    body = completion(json.dumps(VALID_EVAL))
    body["usage"] = {"prompt_tokens": 900, "completion_tokens": 300, "total_tokens": 1200,
                     "completion_tokens_details": {"reasoning_tokens": 120}}
    up = Upstream(httpx2.Response(200, json=body, headers={
        "x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "6800",
        "x-ratelimit-limit-requests": "1000", "x-request-id": "req_1"}))
    p = make(up)
    p.evaluate_answer("data_analyst", "en", "intern", "Q?", "A")
    rec = p.usage_log[-1]
    assert (rec["prompt_tokens"], rec["completion_tokens"], rec["reasoning_tokens"], rec["total_tokens"]) == (900, 300, 120, 1200)
    assert rec["ratelimit"] == {"x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "6800",
                                "x-ratelimit-limit-requests": "1000"}
    assert rec["finish_reason"] == "stop" and rec["model"] == "openai/gpt-oss-120b"


# ------------------------------------------------------------------ invalid output -> one retry
def test_invalid_json_is_retried_once_with_feedback(groq_env):
    up = Upstream(completion("not json at all"), completion(json.dumps(VALID_EVAL)))
    assert make(up).evaluate_answer("data_analyst", "en", "intern", "Q?", "A").relevance == 4
    assert len(up.requests) == 2
    assert "previous reply was invalid" in up.body(1)["messages"][1]["content"]


def test_schema_violation_twice_raises_bad_output(groq_env):
    bad = completion(json.dumps({**VALID_EVAL, "relevance": 7}))
    up = Upstream(bad, bad)
    with pytest.raises(LLMBadOutputError):
        make(up).evaluate_answer("data_analyst", "en", "intern", "Q?", "A")
    assert len(up.requests) == 2


@pytest.mark.parametrize("first", [
    completion('{"relevance": 4, "structure"', finish_reason="length"),  # truncated
    completion("", finish_reason="stop"),                                # empty content
    httpx2.Response(400, json={"error": {"message": "Failed to validate JSON", "type": "invalid_request_error",
                                         "code": "json_validate_failed"}}),
])
def test_truncated_empty_or_provider_json_failure_is_retried(groq_env, first):
    up = Upstream(first, completion(json.dumps(VALID_EVAL)))
    assert make(up).evaluate_answer("data_analyst", "en", "intern", "Q?", "A").structure == 3
    assert len(up.requests) == 2


# ------------------------------------------------------------------ transport errors: no output retry
def test_rate_limit_maps_retry_after_and_is_not_retried(groq_env):
    up = Upstream(httpx2.Response(429, headers={"retry-after": "7"}, json={"error": {
        "message": "Rate limit reached for model in organization org_SECRET123", "type": "tokens",
        "code": "rate_limit_exceeded"}}))
    with pytest.raises(LLMRateLimitError) as ei:
        make(up).evaluate_answer("data_analyst", "en", "intern", "Q?", "A")
    assert ei.value.retry_after_seconds == 7 and ei.value.http_status == 429
    assert "org_SECRET123" not in str(ei.value) and "org_SECRET123" not in ei.value.public_message
    assert len(up.requests) == 1


def test_rate_limit_without_header_uses_default(groq_env):
    up = Upstream(httpx2.Response(429, json={"error": {"message": "slow down"}}))
    with pytest.raises(LLMRateLimitError) as ei:
        make(up).evaluate_answer("data_analyst", "en", "intern", "Q?", "A")
    assert ei.value.retry_after_seconds == 10


def test_timeout_maps_to_timeout_error(groq_env):
    up = Upstream(httpx2.ReadTimeout("timed out"))
    with pytest.raises(LLMTimeoutError) as ei:
        make(up).generate_questions("data_analyst", "en", "intern", 6)
    assert ei.value.http_status == 504 and ei.value.code == "AI_TIMEOUT"


@pytest.mark.parametrize("status,cls,code", [
    (401, LLMConfigError, "AI_NOT_CONFIGURED"),
    (404, LLMConfigError, "AI_NOT_CONFIGURED"),
    (500, LLMError, "AI_UPSTREAM_ERROR"),
    (503, LLMError, "AI_UPSTREAM_ERROR"),
])
def test_http_errors_map_to_codes_without_leaking_text(groq_env, status, cls, code):
    up = Upstream(httpx2.Response(status, json={"error": {"message": "internal detail org_SECRET123"}}))
    with pytest.raises(cls) as ei:
        make(up).evaluate_answer("data_analyst", "en", "intern", "Q?", "A")
    assert ei.value.code == code
    assert "org_SECRET123" not in str(ei.value)


def test_connection_error_maps_to_upstream(groq_env):
    up = Upstream(httpx2.ConnectError("refused"))
    with pytest.raises(LLMError) as ei:
        make(up).evaluate_answer("data_analyst", "en", "intern", "Q?", "A")
    assert ei.value.code == "AI_UPSTREAM_ERROR"


# ------------------------------------------------------------------ configuration
@pytest.mark.parametrize("value", [None, "", "  ", "your-groq-key-here", "<paste key>", "changeme"])
def test_placeholder_keys(value):
    assert is_placeholder_key(value)


def test_real_looking_key_is_not_placeholder():
    assert not is_placeholder_key(FAKE_KEY)


@pytest.mark.parametrize("value", [None, "your-groq-key-here"])
def test_groq_requires_real_key(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("GROQ_API_KEY", raising=False)
    else:
        monkeypatch.setenv("GROQ_API_KEY", value)
    with pytest.raises(LLMConfigError, match="GROQ_API_KEY"):
        get_provider("groq")


def test_invalid_response_format_setting(groq_env):
    groq_env.setenv("GROQ_RESPONSE_FORMAT", "yaml")
    with pytest.raises(LLMConfigError):
        get_provider("groq")


def test_get_provider_builds_groq(groq_env):
    p = get_provider("groq")
    assert isinstance(p, GroqProvider) and p.name == "groq" and p.is_mock is False


# ------------------------------------------------------------------ HTTP API mapping
class _Raising:
    name, is_mock = "groq", False

    def __init__(self, exc):
        self.exc = exc

    def generate_questions(self, *a, **kw):
        raise self.exc

    def evaluate_answer(self, *a, **kw):
        raise self.exc


@pytest.mark.parametrize("exc,status,code", [
    (LLMRateLimitError("groq: rate limited org_SECRET123", retry_after_seconds=12), 429, "AI_RATE_LIMITED"),
    (LLMTimeoutError("groq: request timed out"), 504, "AI_TIMEOUT"),
    (LLMBadOutputError("groq: invalid output org_SECRET123"), 502, "AI_BAD_OUTPUT"),
    (LLMError("groq: HTTP 500 org_SECRET123"), 502, "AI_UPSTREAM_ERROR"),
    (LLMConfigError("groq: API key was rejected (HTTP 401); check GROQ_API_KEY"), 503, "AI_NOT_CONFIGURED"),
])
def test_api_maps_ai_errors(db_url, exc, status, code):
    app = create_app(database_url=db_url, provider_factory=lambda: _Raising(exc))
    with TestClient(app) as c:
        r = c.post("/sessions", json={"role": "data_analyst"})
        assert r.status_code == status
        body = r.json()
        assert body["code"] == code and isinstance(body["detail"], str)
        assert "org_SECRET123" not in r.text
        if status == 429:
            assert body["retry_after_seconds"] == 12 and r.headers["retry-after"] == "12"
        assert c.get("/sessions").json() == []  # nothing saved on failure


def test_api_answer_rate_limited_keeps_session(db_url):
    from app.llm import MockProvider

    state = {"provider": MockProvider()}
    app = create_app(database_url=db_url, provider_factory=lambda: state["provider"])
    with TestClient(app) as c:
        s = c.post("/sessions", json={"role": "data_analyst"}).json()
        state["provider"] = _Raising(LLMRateLimitError("groq: rate limited", retry_after_seconds=5))
        qid = s["questions"][0]["id"]
        r = c.post(f"/questions/{qid}/answers", json={"text": "My answer"})
        assert r.status_code == 429 and r.json()["code"] == "AI_RATE_LIMITED"
        assert c.get(f"/sessions/{s['id']}").json()["questions"][0]["answer"] is None


def test_health_and_session_with_unconfigured_groq(db_url, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "your-groq-key-here")
    app = create_app(database_url=db_url, provider_factory=lambda: get_provider("groq"))
    with TestClient(app) as c:
        h = c.get("/health").json()
        assert h["llm_ready"] is False and h["is_mock"] is False and "GROQ_API_KEY" in h["detail"]
        r = c.post("/sessions", json={"role": "data_analyst"})
        assert r.status_code == 503 and r.json()["code"] == "AI_NOT_CONFIGURED"
