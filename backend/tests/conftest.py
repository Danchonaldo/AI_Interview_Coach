import os
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
# Tests must never hit a real provider or the developer's database.
os.environ["LLM_PROVIDER"] = "mock"
os.environ["STT_PROVIDER"] = "mock"  # backend/.env must not switch tests to real Whisper
# `app.main` builds a module-level app on import, which opens (and migrates) DATABASE_URL.
# Point it at a throw-away file so test runs never touch backend/data/interview_coach.db.
_IMPORT_DB_DIR = tempfile.mkdtemp(prefix="interview_coach_tests_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_IMPORT_DB_DIR, 'import.db').as_posix()}"

from app.llm import MockProvider  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture
def db_url(tmp_path):
    return f"sqlite:///{(tmp_path / 'test.db').as_posix()}"


@pytest.fixture
def client(db_url):
    app = create_app(database_url=db_url, provider_factory=MockProvider)
    with TestClient(app) as c:
        yield c
