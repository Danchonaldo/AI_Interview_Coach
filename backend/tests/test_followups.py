"""Adaptive follow-ups: insertion rules, ordering and the per-session limit (no loops)."""
import pytest
from fastapi.testclient import TestClient

from app.llm import Evaluation, MockProvider
from app.main import create_app


class ScriptedProvider(MockProvider):
    """Mock questions; evaluation is controlled by the test. Records what was sent to the 'LLM'."""

    name, is_mock = "scripted", True

    def __init__(self):
        self.scores = (2, 2, 2)
        self.follow_up = "Which exact query did you write, and how long did it take to run before and after?"
        self.sent_answers: list[str] = []

    def evaluate_answer(self, role, language, level, question, answer, category=None):
        self.sent_answers.append(answer)
        r, s, sp = self.scores
        return Evaluation(relevance=r, structure=s, specificity=sp, feedback="fb", improved_answer="ia",
                          top_fix="fix", follow_up=self.follow_up)


@pytest.fixture
def scripted(db_url):
    p = ScriptedProvider()
    app = create_app(database_url=db_url, provider_factory=lambda: p)
    with TestClient(app) as c:
        yield c, p


def answer(c, qid, text="It was fine."):
    r = c.post(f"/questions/{qid}/answers", json={"text": text})
    assert r.status_code == 201, r.text
    return r.json()


def test_follow_up_is_inserted_after_the_answered_question(scripted):
    c, p = scripted
    s = c.post("/sessions", json={"role": "data_analyst", "num_questions": 6}).json()
    q1, q2 = s["questions"][0], s["questions"][1]
    r = answer(c, q1["id"])
    # v1 AnswerOut fields stay at the top level
    assert r["question_id"] == q1["id"] and r["evaluation"]["relevance"] == 2 and "follow_up" not in r["evaluation"]
    fu = r["follow_up"]
    assert fu["kind"] == "follow_up" and fu["parent_question_id"] == q1["id"] and fu["source"] == "follow_up"
    assert fu["position"] == 2 and fu["category"] == q1["category"] and fu["text"] == p.follow_up
    assert r["next_question_id"] == fu["id"]
    assert r["progress"] == {"answered": 1, "total_questions": 7, "follow_ups_used": 1}

    got = c.get(f"/sessions/{s['id']}").json()
    assert [q["id"] for q in got["questions"]][:3] == [q1["id"], fu["id"], q2["id"]]
    assert [q["position"] for q in got["questions"]] == list(range(1, 8))
    assert got["follow_ups_used"] == 1 and got["current_question_id"] == fu["id"]


def test_no_follow_up_for_follow_up_reanswer_or_strong_answer(scripted):
    c, p = scripted
    s = c.post("/sessions", json={"role": "data_analyst", "num_questions": 6}).json()
    q1, q2 = s["questions"][0], s["questions"][1]
    fu = answer(c, q1["id"])["follow_up"]
    assert answer(c, fu["id"])["follow_up"] is None  # never a follow-up of a follow-up
    assert answer(c, q1["id"], "Second attempt.")["follow_up"] is None  # re-answer adds nothing
    p.scores = (4, 4, 5)  # strong answer: proposed follow-up is ignored
    assert answer(c, q2["id"])["follow_up"] is None
    p.scores, p.follow_up = (1, 1, 1), ""  # model proposed nothing
    assert answer(c, s["questions"][2]["id"])["follow_up"] is None
    assert c.get(f"/sessions/{s['id']}").json()["follow_ups_used"] == 1


def test_follow_up_limit_stops_the_interview_from_growing(scripted):
    c, p = scripted
    s = c.post("/sessions", json={"role": "python_developer", "num_questions": 8}).json()
    base = [q["id"] for q in s["questions"]]
    inserted = 0
    for i, qid in enumerate(base):
        p.follow_up = f"Follow-up number {i}: what exactly did you do yourself in that case?"
        r = answer(c, qid)
        inserted += r["follow_up"] is not None
        assert r["progress"]["follow_ups_used"] <= 3
    assert inserted == 3
    got = c.get(f"/sessions/{s['id']}").json()
    assert len(got["questions"]) == 8 + 3 and got["follow_ups_used"] == 3
    # every follow-up sits right after its parent
    for i, q in enumerate(got["questions"]):
        if q["kind"] == "follow_up":
            assert got["questions"][i - 1]["id"] == q["parent_question_id"]


def test_follow_up_comes_next_even_if_earlier_questions_were_skipped(scripted):
    c, p = scripted
    s = c.post("/sessions", json={"role": "data_analyst", "num_questions": 6}).json()
    q1, q2, q3 = (q["id"] for q in s["questions"][:3])
    r = answer(c, q2)  # q1 skipped
    assert r["next_question_id"] == r["follow_up"]["id"]
    p.scores = (5, 5, 5)
    assert answer(c, r["follow_up"]["id"])["next_question_id"] == q3
    last = s["questions"][-1]["id"]
    assert answer(c, last)["next_question_id"] == q1  # wraps around to the skipped question
    assert c.get(f"/sessions/{s['id']}").json()["current_question_id"] == q1


def test_duplicate_follow_up_text_is_not_inserted(scripted):
    c, p = scripted
    s = c.post("/sessions", json={"role": "data_analyst", "num_questions": 6}).json()
    answer(c, s["questions"][0]["id"])
    r = answer(c, s["questions"][2]["id"])  # same follow-up text proposed again
    assert r["follow_up"] is None


def test_answer_contacts_are_masked_before_the_llm_but_stored_as_typed(scripted):
    c, p = scripted
    s = c.post("/sessions", json={"role": "data_analyst", "num_questions": 6}).json()
    qid = s["questions"][0]["id"]
    text = "Contact me at fake.person@example.com or +7 700 000 00 00. I cleaned 300 rows."
    r = answer(c, qid, text)
    assert "fake.person@example.com" not in p.sent_answers[-1] and "[EMAIL]" in p.sent_answers[-1]
    assert "[PHONE]" in p.sent_answers[-1] and "300 rows" in p.sent_answers[-1]
    assert r["text"] == text  # local storage keeps the user's own text


def test_finished_session_and_errors_have_codes(scripted):
    c, p = scripted
    s = c.post("/sessions", json={"role": "data_analyst", "num_questions": 6}).json()
    assert c.post(f"/sessions/{s['id']}/finish").json()["code"] == "NOTHING_ANSWERED"
    answer(c, s["questions"][0]["id"])
    c.post(f"/sessions/{s['id']}/finish")
    r = c.post(f"/questions/{s['questions'][1]['id']}/answers", json={"text": "late"})
    assert r.status_code == 409 and r.json()["code"] == "SESSION_FINISHED"
    assert c.get("/sessions/999").json()["code"] == "NOT_FOUND"
    assert c.post("/questions/999/answers", json={"text": "x"}).json()["code"] == "NOT_FOUND"


def test_max_follow_ups_env_zero_disables_them(db_url, monkeypatch):
    monkeypatch.setenv("MAX_FOLLOW_UPS", "0")
    p = ScriptedProvider()
    with TestClient(create_app(database_url=db_url, provider_factory=lambda: p)) as c:
        s = c.post("/sessions", json={"role": "data_analyst"}).json()
        assert s["max_follow_ups"] == 0
        assert answer(c, s["questions"][0]["id"])["follow_up"] is None


def test_mock_provider_proposes_follow_up_only_for_weak_answers():
    m = MockProvider()
    weak = m.evaluate_answer("data_analyst", "en", "intern", "Tell me about a project.", "I like data.")
    strong = m.evaluate_answer(
        "data_analyst", "en", "intern", "Tell me about a project.",
        "In my internship last year the situation was that weekly reports took two days. My task was to "
        "automate them. I used Python and pandas, I wrote a script and I built a dashboard in Power BI. "
        "As a result report time was reduced by 80% and I learned SQL. I presented it to the team and I "
        "documented the process so others could reuse it in later projects without my help at all.",
    )
    assert weak.follow_up and not strong.follow_up
    assert m.evaluate_answer("data_analyst", "ru", "intern", "Вопрос?", "Не знаю.").follow_up.startswith("Что")
