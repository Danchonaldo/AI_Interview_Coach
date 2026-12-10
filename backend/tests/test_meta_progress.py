"""GET /meta and GET /progress (API contract) — the frontend reads these instead of hardcoding.

XP rules (app/player.py): level 1 at start, finished training +50, finished simulation +100,
200 XP per level, mock sessions give nothing, a session never counts twice.
"""
import pytest
from fastapi.testclient import TestClient

from app.llm import MockProvider
from app.main import create_app

GOOD = (
    "In my internship the situation was that reports took two days. My task was to automate them. "
    "I used Python and pandas, I wrote a script and built a dashboard. As a result time fell by 80%."
)


class RealLikeProvider(MockProvider):
    """Mock behaviour under a real provider's name: lets tests create non-mock sessions offline."""

    name = "groq"
    is_mock = False


@pytest.fixture
def real_client(db_url):
    with TestClient(create_app(database_url=db_url, provider_factory=RealLikeProvider)) as c:
        yield c


@pytest.fixture
def mixed(db_url):
    """Two apps on one database: one grades with the mock, one with a (fake) real provider."""
    with TestClient(create_app(database_url=db_url, provider_factory=MockProvider)) as mock, \
            TestClient(create_app(database_url=db_url, provider_factory=RealLikeProvider)) as real:
        yield mock, real


def test_meta_lists_what_the_backend_accepts(client):
    m = client.get("/meta").json()
    ids = [p["id"] for p in m["professions"]]
    assert ids == ["data_analyst", "frontend", "python_developer", "qa_engineer"]  # legacy marketing_intern not offered
    labels = {p["id"]: p["label"] for p in m["professions"]}
    assert labels["frontend"] == {"en": "Frontend Developer", "ru": "Frontend-разработчик"}
    assert labels["qa_engineer"] == {"en": "QA Engineer", "ru": "QA-инженер"}
    assert m["professions"][0]["label"] == {"en": "Data Analyst", "ru": "Аналитик данных"}
    assert m["levels"] == ["intern", "junior"] and m["languages"] == ["en", "ru"]
    assert m["modes"] == ["training", "simulation"]
    assert m["limits"]["num_questions"] == {"min": 6, "max": 8, "default": 7}
    assert m["limits"]["max_follow_ups"] == 3 and m["limits"]["resume_max_mb"] == 2
    # every advertised profession is accepted by POST /sessions
    for pid in ids:
        assert client.post("/sessions", json={"role": pid}).status_code == 201


def test_every_profession_has_mock_questions_in_both_languages(client):
    from app.question_bank import BANK
    from app.schemas import NEW_SESSION_ROLES, ROLE_LABELS
    assert set(BANK) == set(ROLE_LABELS)  # legacy roles keep mock questions too
    for pid in NEW_SESSION_ROLES:  # only offered professions can start a new session
        for lang in ("en", "ru"):
            r = client.post("/sessions", json={"role": pid, "language": lang, "num_questions": 8})
            assert r.status_code == 201, (pid, lang)
            texts = [q["text"] for q in r.json()["questions"]]
            assert len(texts) == 8 and len(set(texts)) == 8
            assert any("а" <= ch <= "я" for ch in texts[0].lower()) == (lang == "ru")


def finish_one(client, mode, text=GOOD, role="data_analyst"):
    s = client.post("/sessions", json={"role": role, "mode": mode, "num_questions": 6}).json()
    client.post(f"/questions/{s['questions'][0]['id']}/answers", json={"text": text})
    return client.post(f"/sessions/{s['id']}/finish").json()


def test_new_player_is_level_1_with_no_xp(client):
    p = client.get("/progress").json()
    assert p["points"] == [] and p["latest_vs_first"] is None
    assert p["player"] == {
        "level": 1, "xp": 0, "xp_in_level": 0, "xp_per_level": 200,
        "xp_per_mode": {"training": 50, "simulation": 100},
        "counted_sessions": 0, "excluded_mock_sessions": 0,
    }


def test_progress_points_in_order_and_filters(real_client):
    a = finish_one(real_client, "training", "I like data.")
    real_client.post("/sessions", json={"role": "data_analyst"})  # unfinished: not a point, no XP
    p1 = real_client.get("/progress").json()
    assert [x["session_id"] for x in p1["points"]] == [a["id"]] and p1["latest_vs_first"] is None
    b = finish_one(real_client, "simulation")
    p = real_client.get("/progress").json()
    assert [x["session_id"] for x in p["points"]] == [a["id"], b["id"]]
    pt = p["points"][1]
    assert pt["overall"] == b["summary"]["overall"] and pt["mode"] == "simulation" and pt["is_mock"] is False
    assert p["latest_vs_first"]["overall"] == round(b["summary"]["overall"] - a["summary"]["overall"], 2)
    only_sim = real_client.get("/progress", params={"mode": "simulation"}).json()
    assert [x["session_id"] for x in only_sim["points"]] == [b["id"]]
    assert real_client.get("/progress", params={"role": "python_developer"}).json()["points"] == []
    # filters narrow the chart, not the player's XP
    assert only_sim["player"]["xp"] == 150


def test_xp_per_mode_and_level_every_200(real_client):
    finish_one(real_client, "training")
    assert real_client.get("/progress").json()["player"]["xp"] == 50
    finish_one(real_client, "simulation")
    p = real_client.get("/progress").json()["player"]
    assert (p["xp"], p["level"], p["xp_in_level"]) == (150, 1, 150)
    finish_one(real_client, "training")  # 200 XP -> level 2, empty bar
    p = real_client.get("/progress").json()["player"]
    assert (p["xp"], p["level"], p["xp_in_level"], p["counted_sessions"]) == (200, 2, 0, 3)
    finish_one(real_client, "simulation")
    finish_one(real_client, "simulation")  # 400 XP -> level 3
    p = real_client.get("/progress").json()["player"]
    assert (p["xp"], p["level"], p["xp_in_level"]) == (400, 3, 0)


def test_finishing_twice_does_not_add_xp(real_client):
    s = finish_one(real_client, "simulation")
    for _ in range(3):
        assert real_client.post(f"/sessions/{s['id']}/finish").status_code == 200
        real_client.get(f"/sessions/{s['id']}")
    p = real_client.get("/progress").json()
    assert p["player"]["xp"] == 100 and p["player"]["counted_sessions"] == 1
    assert [x["session_id"] for x in p["points"]] == [s["id"]]


def test_mock_sessions_give_no_xp_and_stay_off_the_chart(mixed):
    mock, real = mixed
    m1 = finish_one(mock, "simulation")
    finish_one(mock, "training")
    p = real.get("/progress").json()
    assert p["points"] == [] and p["player"]["xp"] == 0 and p["player"]["level"] == 1
    assert p["player"]["excluded_mock_sessions"] == 2
    r = finish_one(real, "training")
    p = real.get("/progress").json()
    assert [x["session_id"] for x in p["points"]] == [r["id"]]
    assert p["player"]["xp"] == 50 and p["player"]["counted_sessions"] == 1
    # mock sessions are still listed in the history, just not counted as progress
    ids = [s["id"] for s in real.get("/sessions").json()]
    assert m1["id"] in ids and r["id"] in ids


def test_marketing_intern_is_not_offered_for_new_sessions(client):
    r = client.post("/sessions", json={"role": "marketing_intern", "language": "en", "level": "intern"})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"


def test_legacy_marketing_session_still_works(client, db_url):
    """An old marketing_intern session (v1) stays readable, can be finished and keeps its label."""
    import sqlite3

    sid = client.post("/sessions", json={"role": "python_developer", "language": "ru", "level": "intern"}).json()["id"]
    con = sqlite3.connect(db_url.removeprefix("sqlite:///"))
    with con:
        con.execute("UPDATE interviewsession SET role = 'marketing_intern' WHERE id = ?", (sid,))
    con.close()
    s = client.get(f"/sessions/{sid}").json()
    assert s["role"] == "marketing_intern" and s["role_label"] == "Стажёр по маркетингу"
    q = s["questions"][0]["id"]
    assert client.post(f"/questions/{q}/answers", json={"text": "Я вела страницу студклуба и подняла охват."}).status_code == 201
    assert client.post(f"/sessions/{sid}/finish").status_code == 200
    items = client.get("/sessions").json()
    assert [i["role_label"] for i in items if i["id"] == sid] == ["Стажёр по маркетингу"]
    assert client.get("/progress").status_code == 200
