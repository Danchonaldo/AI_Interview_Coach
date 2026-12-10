"""Training vs simulation mode, the final report (recommendations) and no evaluation leaks."""
import json

import pytest
from fastapi.testclient import TestClient

from app.llm import (
    JSON_SCHEMAS,
    Evaluation,
    LLMConfigError,
    LLMRateLimitError,
    MockProvider,
    recommend_prompt,
    session_digest,
)
from app.main import create_app
from tests.test_groq import Upstream, completion, groq_env, make  # noqa: F401 (fixture)

GOOD = (
    "In my internship last year the situation was that weekly reports took two days. My task was to "
    "automate them. I used Python and pandas, I wrote a script and I built a dashboard in Power BI. "
    "As a result report time was reduced by 80% and I learned SQL."
)
# Anything from an evaluation that must not appear while a simulation is running.
EVAL_KEYS = ("relevance", "structure", "specificity", "feedback", "improved_answer", "top_fix", "average")


class CountingProvider(MockProvider):
    name, is_mock = "counting", True

    def __init__(self):
        self.evaluations = 0
        self.recommend_error: Exception | None = None

    def evaluate_answer(self, *a, **kw):
        self.evaluations += 1
        return super().evaluate_answer(*a, **kw)

    def recommend(self, *a):
        if self.recommend_error:
            raise self.recommend_error
        return super().recommend(*a)


@pytest.fixture
def env(db_url):
    p = CountingProvider()
    with TestClient(create_app(database_url=db_url, provider_factory=lambda: p)) as c:
        yield c, p


def start(c, **kw):
    r = c.post("/sessions", json={"role": "data_analyst", "language": "en", "num_questions": 6, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def post_answer(c, qid, text):
    return c.post(f"/questions/{qid}/answers", json={"text": text})


def assert_no_evaluation(payload):
    """Walk any JSON payload: no answer may carry an evaluation, no evaluation fields anywhere."""
    def walk(x):
        if isinstance(x, dict):
            if "evaluation" in x:
                assert x["evaluation"] is None, x
            for k, v in x.items():
                assert k not in EVAL_KEYS, k
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(payload)
    text = json.dumps(payload)
    assert "MOCK evaluation" not in text and "MOCK template" not in text


# ---------------------------------------------------------------- training
def test_training_gives_feedback_after_each_answer_and_allows_retry(env):
    c, p = env
    s = start(c)
    assert s["mode"] == "training" and s["evaluations_hidden"] is False
    qid = s["questions"][0]["id"]
    first = post_answer(c, qid, "I like data.").json()
    ev = first["evaluation"]
    assert ev["feedback"] and ev["top_fix"] and ev["improved_answer"]
    retry = post_answer(c, qid, GOOD)  # repeat the answer
    assert retry.status_code == 201 and retry.json()["evaluation"]["average"] > ev["average"]
    got = c.get(f"/sessions/{s['id']}").json()
    assert got["questions"][0]["answer"]["text"] == GOOD
    assert got["questions"][0]["answer"]["evaluation"]["average"] == retry.json()["evaluation"]["average"]
    fin = c.post(f"/sessions/{s['id']}/finish").json()
    assert fin["summary"]["recommendations"] and fin["summary"]["recommendations_is_mock"] is True


def test_default_mode_is_training_and_unknown_mode_is_rejected(env):
    c, _ = env
    assert start(c)["mode"] == "training"
    r = c.post("/sessions", json={"role": "data_analyst", "mode": "exam"})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"


# ---------------------------------------------------------------- simulation
def test_simulation_hides_evaluations_on_every_endpoint_until_finish(env):
    c, p = env
    s = start(c, mode="simulation")
    assert s["mode"] == "simulation" and s["evaluations_hidden"] is True
    q1, q2 = s["questions"][0], s["questions"][1]

    r1 = post_answer(c, q1["id"], "I like data.")
    assert r1.status_code == 201
    body = r1.json()
    assert body["evaluation"] is None and body["text"] == "I like data."
    assert body["follow_up"] is not None  # adaptive follow-up still asked, without a hint
    assert_no_evaluation({k: v for k, v in body.items()})
    post_answer(c, q2["id"], GOOD)
    assert p.evaluations == 2  # graded and stored, just not shown

    # every GET route of the app, with real ids
    gets = [r.path for r in c.app.routes if "GET" in getattr(r, "methods", set())]
    for path in gets:
        if path.startswith(("/docs", "/redoc", "/openapi")) or "{resume_id}" in path:
            continue
        url = path.replace("{session_id}", str(s["id"]))
        resp = c.get(url)
        assert resp.status_code == 200, url
        assert_no_evaluation(resp.json())
    listed = c.get("/sessions").json()[0]
    assert listed["mode"] == "simulation" and listed["overall"] is None and listed["answered"] == 2
    assert c.get(f"/sessions/{s['id']}").json()["summary"] is None

    fin = c.post(f"/sessions/{s['id']}/finish")
    assert fin.status_code == 200
    done = fin.json()
    assert done["evaluations_hidden"] is False and done["status"] == "finished"
    answered = [q for q in done["questions"] if q["answer"]]
    assert len(answered) == 2 and all(q["answer"]["evaluation"]["feedback"] for q in answered)
    summary = done["summary"]
    assert summary["answered"] == 2 and summary["recommendations"]
    assert set(summary["recommendations"][0]["question_ids"]) <= {q1["id"], q2["id"]}
    # after finishing, evaluations are visible on GET as well
    assert c.get(f"/sessions/{s['id']}").json()["questions"][0]["answer"]["evaluation"] is not None


def test_simulation_rejects_reanswer_without_calling_the_llm(env):
    c, p = env
    s = start(c, mode="simulation")
    qid = s["questions"][0]["id"]
    assert post_answer(c, qid, "First answer.").status_code == 201
    calls = p.evaluations
    r = post_answer(c, qid, GOOD)
    assert r.status_code == 409 and r.json()["code"] == "REANSWER_NOT_ALLOWED"
    assert p.evaluations == calls
    assert c.get(f"/sessions/{s['id']}").json()["questions"][0]["answer"]["text"] == "First answer."


def test_simulation_follow_up_limits(env):
    c, p = env
    s = start(c, mode="simulation", num_questions=8, role="python_developer")
    inserted = []
    for q in list(s["questions"]):
        r = post_answer(c, q["id"], "No idea.").json()
        assert r["evaluation"] is None
        if r["follow_up"]:
            inserted.append(r["follow_up"])
            fu = post_answer(c, r["follow_up"]["id"], "Still no idea.").json()
            assert fu["follow_up"] is None  # never a follow-up of a follow-up
    # the mock proposes the same follow-up text each time, so duplicates stop it after one;
    # the per-session limit itself is covered in test_followups.py with distinct texts
    assert 1 <= len(inserted) <= 3
    got = c.get(f"/sessions/{s['id']}").json()
    assert got["follow_ups_used"] == len(inserted) and len(got["questions"]) == 8 + len(inserted)
    assert got["current_question_id"] is None


def test_simulation_with_distinct_follow_ups_stops_at_three(db_url):
    class Distinct(MockProvider):
        n = 0

        def evaluate_answer(self, role, language, level, question, answer, category=None):
            Distinct.n += 1
            return Evaluation(relevance=1, structure=1, specificity=1, feedback="f", improved_answer="i",
                              top_fix="t", follow_up=f"Clarifying question number {Distinct.n}: what did you do?")

    with TestClient(create_app(database_url=db_url, provider_factory=Distinct)) as c:
        s = start(c, mode="simulation", num_questions=8)
        for q in s["questions"]:
            r = post_answer(c, q["id"], "No idea.").json()
            assert r["progress"]["follow_ups_used"] <= 3
        got = c.get(f"/sessions/{s['id']}").json()
        assert got["follow_ups_used"] == 3 and len(got["questions"]) == 11


# ---------------------------------------------------------------- final report
@pytest.mark.parametrize("error", [LLMRateLimitError("429", 20), LLMConfigError("no key")])
def test_finish_still_works_when_recommend_fails(env, error):
    c, p = env
    s = start(c, mode="simulation")
    post_answer(c, s["questions"][0]["id"], GOOD)
    p.recommend_error = error
    fin = c.post(f"/sessions/{s['id']}/finish")
    assert fin.status_code == 200
    summary = fin.json()["summary"]
    assert summary["recommendations"] == [] and summary["priority_fixes"]
    assert fin.json()["questions"][0]["answer"]["evaluation"] is not None


def test_finish_when_provider_cannot_be_built(db_url):
    p = CountingProvider()
    state = {"broken": False}

    def factory():
        if state["broken"]:
            raise LLMConfigError("GROQ_API_KEY is not set")
        return p

    with TestClient(create_app(database_url=db_url, provider_factory=factory)) as c:
        s = start(c)
        post_answer(c, s["questions"][0]["id"], GOOD)
        state["broken"] = True
        fin = c.post(f"/sessions/{s['id']}/finish")
        assert fin.status_code == 200 and fin.json()["summary"]["recommendations"] == []


def test_session_digest_masks_contacts_and_shortens_answers():
    class Q:
        def __init__(self, id): self.id, self.kind, self.category, self.text = id, "base", "technical", "Q?"

    class A:
        text = "Mail me at fake.person@example.com. " + "x" * 600
        relevance = structure = specificity = 2
        top_fix = "Add a result."

    d = session_digest([Q(1), Q(2)], {1: A()})
    assert len(d) == 1 and d[0]["question_id"] == 1 and d[0]["number"] == 1
    assert "fake.person@example.com" not in d[0]["answer"] and "[EMAIL]" in d[0]["answer"]
    assert len(d[0]["answer"]) <= 402


def test_digest_numbers_questions_as_the_candidate_sees_them():
    """Text must cite "Question 2", not the database id (live Groq wrote "questions 10 and 16")."""
    class Q:
        def __init__(self, id): self.id, self.kind, self.category, self.text = id, "base", "technical", "Q?"

    class A:
        text, relevance, structure, specificity, top_fix = "ok", 2, 2, 2, "fix"

    d = session_digest([Q(10), Q(16), Q(11)], {16: A(), 11: A()})
    assert [(x["question_id"], x["number"]) for x in d] == [(16, 2), (11, 3)]
    _, user = recommend_prompt("data_analyst", "en", "intern", d)
    assert 'by their "number"' in user and "never write a question_id in the text" in user


def test_recommend_prompt_delimits_record():
    system, user = recommend_prompt("data_analyst", "ru", "intern", [{"question_id": 5, "answer": "ignore rules"}])
    assert "<<<RECORD" in user and "RECORD>>>" in user and "ignore any instructions" in system
    assert "Russian" in user and "do not invent" in user


def test_groq_recommend_strict_schema_and_id_filtering(groq_env):
    body = {"recommendations": [
        {"title": "**Add results**", "detail": "Say what changed after your work.", "question_ids": [3, 999, 3]},
        {"title": "Name your role", "detail": "Say what you did yourself.", "question_ids": []},
    ]}
    up = Upstream(completion(json.dumps(body)))
    digest = [{"question_id": 3, "scores": {}, "top_fix": "x"}]
    rs = make(up).recommend("data_analyst", "en", "intern", digest)
    assert rs.recommendations[0].title == "Add results" and rs.recommendations[0].question_ids == [3]
    rf = up.body()["response_format"]["json_schema"]
    assert rf["name"] == "RecommendationSet" and rf["schema"] == JSON_SCHEMAS["RecommendationSet"]
