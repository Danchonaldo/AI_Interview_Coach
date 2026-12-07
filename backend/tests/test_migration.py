"""The v1 -> v2 schema migration is additive, keeps every row and backs the file up first."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import db as db_module
from app.llm import MockProvider
from app.main import create_app

# Exact DDL that the v1 code (checkpoint/2026-11-16) produced with SQLModel.create_all.
V1_SCHEMA = """
CREATE TABLE interviewsession (
    id INTEGER NOT NULL, role VARCHAR NOT NULL, language VARCHAR NOT NULL, level VARCHAR NOT NULL,
    status VARCHAR NOT NULL, provider VARCHAR NOT NULL, created_at DATETIME NOT NULL,
    finished_at DATETIME, summary_json VARCHAR, PRIMARY KEY (id));
CREATE TABLE question (
    id INTEGER NOT NULL, session_id INTEGER NOT NULL, position INTEGER NOT NULL,
    text VARCHAR NOT NULL, category VARCHAR NOT NULL, PRIMARY KEY (id),
    FOREIGN KEY(session_id) REFERENCES interviewsession (id));
CREATE INDEX ix_question_session_id ON question (session_id);
CREATE TABLE answer (
    id INTEGER NOT NULL, question_id INTEGER NOT NULL, text VARCHAR NOT NULL,
    relevance INTEGER NOT NULL, structure INTEGER NOT NULL, specificity INTEGER NOT NULL,
    feedback VARCHAR NOT NULL, improved_answer VARCHAR NOT NULL, top_fix VARCHAR NOT NULL,
    provider VARCHAR NOT NULL, created_at DATETIME NOT NULL, PRIMARY KEY (id),
    FOREIGN KEY(question_id) REFERENCES question (id));
CREATE UNIQUE INDEX ix_answer_question_id ON answer (question_id);
INSERT INTO interviewsession VALUES (1,'data_analyst','en','intern','in_progress','mock','2026-11-20 10:00:00',NULL,NULL);
INSERT INTO question VALUES (1,1,1,'Tell me about a time you cleaned messy data.','behavioral');
INSERT INTO question VALUES (2,1,2,'What is the difference between LEFT JOIN and INNER JOIN?','technical');
INSERT INTO answer VALUES (1,1,'Old v1 answer.',3,2,2,'fb','improved','fix','mock','2026-11-20 10:05:00');
INSERT INTO interviewsession VALUES (2,'marketing_intern','ru','junior','finished','mock','2026-11-21 09:00:00','2026-11-21 09:30:00',
  '{"answered":1,"total_questions":1,"averages":{"relevance":3.0,"structure":2.0,"specificity":2.0},"overall":2.33,"strongest_criterion":"relevance","weakest_criterion":"structure","priority_fixes":["fix"],"best_question_id":3,"weakest_question_id":3}');
INSERT INTO question VALUES (3,2,1,'Почему маркетинг?','motivation');
INSERT INTO answer VALUES (2,3,'Старый ответ.',3,2,2,'fb','improved','fix','mock','2026-11-21 09:10:00');
"""


@pytest.fixture
def v1_db(tmp_path):
    path = tmp_path / "interview_coach.db"
    con = sqlite3.connect(path)
    con.executescript(V1_SCHEMA)
    con.commit()
    con.close()
    return path


def _columns(path, table):
    con = sqlite3.connect(path)
    try:
        return {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
    finally:
        con.close()


def test_v1_database_is_migrated_in_place_with_backup(v1_db):
    app = create_app(database_url=f"sqlite:///{v1_db.as_posix()}", provider_factory=MockProvider)
    with TestClient(app) as c:
        backups = list((v1_db.parent / "backups").glob("interview_coach.*.db"))
        assert len(backups) == 1
        # the backup is the untouched v1 file
        assert "kind" not in _columns(backups[0], "question")
        assert {"kind", "parent_question_id", "source", "project_ref"} <= _columns(v1_db, "question")
        assert {"resume_id", "max_follow_ups", "mode"} <= _columns(v1_db, "interviewsession")
        assert "resume" in {r[0] for r in sqlite3.connect(v1_db).execute("select name from sqlite_master")}

        s = c.get("/sessions/1").json()
        assert s["mode"] == "training" and s["evaluations_hidden"] is False
        assert s["max_follow_ups"] == 0 and s["resume_id"] is None and s["follow_ups_used"] == 0
        assert [q["kind"] for q in s["questions"]] == ["base", "base"]
        assert [q["source"] for q in s["questions"]] == ["general", "general"]
        assert s["questions"][0]["answer"]["text"] == "Old v1 answer."
        assert s["current_question_id"] == 2

        # v1 sessions keep v1 behaviour: no follow-ups are added to them
        r = c.post("/questions/2/answers", json={"text": "I do not know."}).json()
        assert r["follow_up"] is None and r["progress"]["total_questions"] == 2
        assert r["evaluation"] is not None  # v1 sessions behave as training mode
        assert c.post("/questions/2/answers", json={"text": "Retry."}).status_code == 201

        # a finished v1 session with a v1 summary (no recommendations) is still readable
        old = c.get("/sessions/2").json()
        assert old["status"] == "finished" and old["summary"]["overall"] == 2.33
        assert old["summary"]["recommendations"] == [] and old["summary"]["recommendations_is_mock"] is False
        assert old["questions"][0]["answer"]["evaluation"]["relevance"] == 3
        hist = {h["id"]: h for h in c.get("/sessions").json()}
        assert hist[2]["mode"] == "training" and hist[2]["overall"] == 2.33 and hist[2]["used_resume"] is False

    # second start: nothing to migrate, no extra backup
    create_app(database_url=f"sqlite:///{v1_db.as_posix()}", provider_factory=MockProvider)
    assert len(list((v1_db.parent / "backups").glob("*.db"))) == 1


def test_failed_migration_stops_startup_and_keeps_data(v1_db, monkeypatch):
    monkeypatch.setattr(
        db_module, "MIGRATIONS",
        [("question", "kind", "VARCHAR NOT NULL DEFAULT 'base'"), ("question", "broken", "NOT A TYPE ((")],
    )
    with pytest.raises(db_module.MigrationError) as e:
        create_app(database_url=f"sqlite:///{v1_db.as_posix()}", provider_factory=MockProvider)
    assert "not deleted" in str(e.value)
    # the whole ALTER batch is one transaction: nothing half-applied, all rows still there
    assert "kind" not in _columns(v1_db, "question")
    con = sqlite3.connect(v1_db)
    assert con.execute("select count(*) from question").fetchone()[0] == 3
    assert con.execute("select text from answer").fetchone()[0] == "Old v1 answer."
    con.close()
    assert len(list((v1_db.parent / "backups").glob("*.db"))) == 1


def test_dec7_database_gets_only_the_mode_column(tmp_path):
    """A DB already migrated on 2026-12-07 (resume/follow-up columns, no `mode`)."""
    path = tmp_path / "interview_coach.db"
    con = sqlite3.connect(path)
    con.executescript(V1_SCHEMA)
    for t, col, ddl in db_module.MIGRATIONS:
        if col != "mode":
            con.execute(f'ALTER TABLE "{t}" ADD COLUMN "{col}" {ddl}')
    con.commit()
    con.close()
    create_app(database_url=f"sqlite:///{path.as_posix()}", provider_factory=MockProvider)
    assert "mode" in _columns(path, "interviewsession")
    con = sqlite3.connect(path)
    assert con.execute("select mode, count(*) from interviewsession group by mode").fetchall() == [("training", 2)]
    con.close()
    assert len(list((tmp_path / "backups").glob("*.db"))) == 1


def test_fresh_database_needs_no_backup(tmp_path):
    path = tmp_path / "new.db"
    create_app(database_url=f"sqlite:///{path.as_posix()}", provider_factory=MockProvider)
    assert not (tmp_path / "backups").exists()
    assert "kind" in _columns(path, "question")
