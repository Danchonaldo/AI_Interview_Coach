"""Regression tests for the AI fixes made after Evaluation v1 (2026-12-10).

Each test names the v1 finding it guards (eval/results/v1-groq/REPORT.md, section 7).
These tests check prompts, wiring and deterministic post-processing; whether the live model
follows the prompts is measured by Evaluation v2, not here.
"""
import json
import random
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.llm import (
    BEHAVIORAL_THEMES,
    Evaluation,
    MockProvider,
    RecommendationSet,
    _clean_recommendations,
    evaluation_prompt,
    ground_improved_answer,
    localize_star_labels,
    pick_behavioral_themes,
    question_prompt,
    recommend_prompt,
    session_digest,
)
from app.main import create_app
from app.rubric import RUBRIC_TEXT, is_star_category
from tests.test_groq import QUESTIONS_RU, Upstream, completion, groq_env, make  # noqa: F401 (fixture)


# ------------------------------------------------------------ finding 1: STAR on technical answers
def test_rubric_has_separate_technical_structure_anchors_and_correctness():
    assert "do NOT require STAR" in RUBRIC_TEXT
    assert "direct answer or definition -> explanation" in RUBRIC_TEXT
    assert "never above 3" in RUBRIC_TEXT  # factual correctness caps RELEVANCE
    assert is_star_category("behavioral") and is_star_category("situational")
    assert not is_star_category("technical") and not is_star_category(None)


def test_technical_prompt_does_not_ask_for_star():
    _, user = evaluation_prompt("python_developer", "en", "intern", "List vs tuple?", "A list is mutable.",
                                category="technical")
    assert "Question type: technical" in user
    assert "STAR, a story or measurable results" in user and "do not lower STRUCTURE" in user
    assert "Check that the technical content is correct" in user
    assert "strong STAR answer" not in user
    assert "Use ONLY facts stated in the candidate answer" in user  # personal facts still grounded


def test_behavioral_prompt_keeps_star():
    _, user = evaluation_prompt("python_developer", "en", "intern", "Tell me about a conflict.", "We argued.",
                                category="behavioral")
    assert "Question type: behavioral" in user and "strong STAR answer" in user
    assert "do not lower STRUCTURE" not in user


def test_unknown_category_lets_the_model_decide():
    _, user = evaluation_prompt("qa_engineer", "en", "junior", "Q?", "A.")
    assert "Question type: not given" in user


class RecordingProvider(MockProvider):
    def __init__(self):
        self.categories: list = []
        self.avoid_lists: list = []

    def generate_questions(self, role, language, level, n, profile=None, avoid=(), themes=None):
        self.avoid_lists.append(list(avoid))
        return super().generate_questions(role, language, level, n, profile)

    def evaluate_answer(self, role, language, level, question, answer, category=None):
        self.categories.append(category)
        return super().evaluate_answer(role, language, level, question, answer)


def test_engine_passes_the_question_category_to_the_grader(db_url):
    p = RecordingProvider()
    with TestClient(create_app(database_url=db_url, provider_factory=lambda: p)) as c:
        s = c.post("/sessions", json={"role": "python_developer", "language": "en", "num_questions": 6}).json()
        for q in s["questions"][:2]:
            assert c.post(f"/questions/{q['id']}/answers", json={"text": "An answer."}).status_code == 201
    assert p.categories == [q["category"] for q in s["questions"][:2]]


def test_groq_evaluation_sends_category_and_localises_top_fix(groq_env):
    body = {"relevance": 3, "structure": 4, "specificity": 3, "feedback": "Хорошо.",
            "improved_answer": "Список изменяемый, кортеж нет.",
            "top_fix": "Ясно разделите ответ на шаги Situation, Task, Action, Result.", "follow_up": ""}
    up = Upstream(completion(json.dumps(body, ensure_ascii=False)))
    ev = make(up).evaluate_answer("python_developer", "ru", "junior", "Чем список отличается от кортежа?",
                                  "Список можно менять.", category="technical")
    assert "Question type: technical" in up.body()["messages"][1]["content"]
    assert ev.top_fix == "Ясно разделите ответ на шаги ситуация, задача, действия, результат."


def test_technical_improved_answer_keeps_knowledge_numbers_but_not_invented_metrics():
    out = ground_improved_answer("A 404 means not found; caching cut latency by 30%.", "It is an error.",
                                 "What does HTTP 404 mean?", metrics_only=True)
    assert "404" in out and "30%" not in out and "[number]" in out


def test_star_list_in_russian_text_is_localised_single_word_is_not():
    assert localize_star_labels("шаги Situation, Task, Action, Result.", "ru") == "шаги ситуация, задача, действия, результат."
    assert localize_star_labels("Метрика Result rate выросла", "ru") == "Метрика Result rate выросла"


# ------------------------------------------------------------ finding 4: level and variety of questions
def test_question_prompt_level_guidance_and_oral_format():
    _, intern = question_prompt("data_analyst", "en", "intern", 7)
    _, junior = question_prompt("python_developer", "ru", "junior", 7)
    assert "Do NOT ask about system design" in intern and "machine-learning models" in intern
    assert "Do NOT ask bare definitions only" in junior
    for user in (intern, junior):
        assert "never ask to write code" in user and "No two questions may ask about the same thing" in user


def test_question_prompt_themes_and_recent_questions_are_included():
    _, user = question_prompt("frontend", "en", "junior", 7, themes=["a", "b"],
                              avoid=["How does the event loop work?"])
    assert "about these themes (one each): a; b." in user
    assert "<<<RECENT\n- How does the event loop work?\nRECENT>>>" in user
    _, plain = question_prompt("frontend", "en", "junior", 7)
    assert "RECENT" not in plain and "themes" not in plain


def test_behavioral_themes_are_drawn_without_repeats():
    a = pick_behavioral_themes(random.Random(1))
    assert a == pick_behavioral_themes(random.Random(1))
    assert len(a) == 2 and len(set(a)) == 2 and set(a) <= set(BEHAVIORAL_THEMES)


def test_groq_generate_questions_sends_random_themes(groq_env):
    up = Upstream(completion(json.dumps(QUESTIONS_RU, ensure_ascii=False)))
    make(up).generate_questions("python_developer", "ru", "intern", 7)
    assert "behavioral questions are about these themes" in up.body()["messages"][1]["content"]


def test_new_session_avoids_questions_of_earlier_sessions_with_same_role_and_language(db_url):
    p = RecordingProvider()
    with TestClient(create_app(database_url=db_url, provider_factory=lambda: p)) as c:
        first = c.post("/sessions", json={"role": "qa_engineer", "language": "en", "num_questions": 6}).json()
        c.post("/sessions", json={"role": "qa_engineer", "language": "ru", "num_questions": 6})
        c.post("/sessions", json={"role": "qa_engineer", "language": "en", "num_questions": 6})
    assert p.avoid_lists[0] == [] and p.avoid_lists[1] == []  # nothing earlier for en / for ru
    assert p.avoid_lists[2] == list(dict.fromkeys(q["text"] for q in first["questions"]))


# ------------------------------------------------------------ finding 5: ungrounded recommendations
def _digest():
    qs = [SimpleNamespace(id=i, text=f"Q{i}", category=c, kind="base")
          for i, c in ((1, "behavioral"), (2, "technical"), (3, "behavioral"))]
    answers = {
        1: SimpleNamespace(text="weak", relevance=3, structure=2, specificity=2, top_fix="Add a result."),
        2: SimpleNamespace(text="good", relevance=5, structure=5, specificity=4, top_fix="Tiny fix."),
        3: SimpleNamespace(text="ok", relevance=4, structure=3, specificity=4, top_fix="Name the result."),
    }
    return session_digest(qs, answers)


def test_digest_lists_weak_criteria():
    d = {x["question_id"]: x["weak_criteria"] for x in _digest()}
    assert d == {1: ["relevance", "structure", "specificity"], 2: [], 3: ["structure"]}


def test_recommendations_do_not_cite_strong_answers_as_problems():
    rs = RecommendationSet.model_validate({"recommendations": [
        {"title": "Add results", "detail": "Questions 1 and 2 have no result.", "question_ids": [1, 2]},
        {"title": "Use STAR everywhere", "detail": "Question 2 lacks STAR.", "question_ids": [2]},
        {"title": "Name your role", "detail": "Question 3.", "question_ids": [3]},
    ]})
    out = _clean_recommendations(rs, _digest()).recommendations
    assert [r.title for r in out] == ["Add results", "Name your role"]
    assert out[0].question_ids == [1]


def test_recommendation_set_is_never_emptied_by_the_filter():
    rs = RecommendationSet.model_validate({"recommendations": [
        {"title": "Keep it up", "detail": "Question 2 was strong.", "question_ids": [2]}]})
    assert len(_clean_recommendations(rs, _digest()).recommendations) == 1


def test_recommend_prompt_grounding_rules():
    _, user = recommend_prompt("qa_engineer", "ru", "intern", _digest())
    assert '"weak_criteria"' in user and 'Never claim that "all"' in user
    assert "STAR advice applies only" in user and 'never "the candidate"' in user


def test_mock_provider_accepts_the_new_arguments():
    m = MockProvider()
    assert isinstance(m.evaluate_answer("frontend", "en", "intern", "Q?", "A.", category="technical"), Evaluation)
    assert m.generate_questions("frontend", "en", "intern", 6, avoid=["x"], themes=["y"]).questions
