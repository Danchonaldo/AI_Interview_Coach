"""Resume upload: validation, local extraction, PII masking, storage and personalised sessions.

All CVs are fictional (tests/fixtures/make_resume_fixtures.py). The mock provider is used, so no
network calls happen.
"""
import io
import json
from pathlib import Path

import pytest
from pypdf import PdfWriter

from app.resume import MAX_BYTES, mask_contacts, mask_pii, normalize_whitespace

FIXTURES = Path(__file__).parent / "fixtures"
EN_PDF = (FIXTURES / "resume_fictional_en.pdf").read_bytes()
RU_PDF = (FIXTURES / "resume_fictional_ru.pdf").read_bytes()
PERSONAL_EN = ["Jordan", "jordan.example@example.com", "555 010 0199", "github.com", "01.02.2004"]
PERSONAL_RU = ["Иван", "Примеров", "ivan.primerov@example.com", "700", "@ivan_primerov", "000000000000", "15.03.2003"]


def blank_pdf(pages: int) -> bytes:
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def upload(client, data: bytes, name="cv.pdf", ctype="application/pdf", **form):
    return client.post("/resumes", files={"file": (name, data, ctype)}, data=form)


# ---------------------------------------------------------------- masking (unit)
def test_mask_pii_removes_contacts_ids_dates_and_name():
    text = (
        "Jordan Example\nPython Developer\nEmail: someone@example.com\nPhone: +1 555 010 0199\n"
        "Links: https://github.com/someone-example, t.me/someone, @some_handle\n"
        "IIN 000000000000, born 01.02.2004\nAddress: 1 Example Street\n"
        "Projects: built a bot with Jordan's friend for 300 users in 2023"
    )
    m = mask_pii(text)
    for secret in ("Jordan", "Example", "someone@example.com", "555", "github.com", "t.me",
                   "@some_handle", "000000000000", "01.02.2004", "1 Example Street"):
        assert secret not in m.text, secret
    assert "[NAME]" in m.text and "Email: [REDACTED]" in m.text and "[LINK], [LINK], [LINK]" in m.text
    assert mask_pii("write to someone@example.com today").text == "write to [EMAIL] today"
    # ordinary facts survive: numbers of users, years, technologies
    assert "300 users" in m.text and "2023" in m.text and "Python Developer" in m.text
    assert {"email", "phone", "link", "date", "id_number", "labeled_field", "name"} <= set(m.pii_found)


def test_title_line_is_not_treated_as_a_name():
    m = mask_pii("Python Developer\nSkills: Python, SQL\nBuilt an API in Python.")
    assert "[NAME]" not in m.text and m.text.count("Python") == 3


def test_russian_contacts_are_masked():
    m = mask_pii("Иван Примеров\nТелефон: +7 (700) 000-00-00\nПочта: ivan@example.com\nИИН 000000000000")
    assert "Иван" not in m.text and "Примеров" not in m.text and "700" not in m.text
    assert "ivan@example.com" not in m.text and "000000000000" not in m.text


def test_mask_contacts_for_answers_keeps_ordinary_numbers():
    out = mask_contacts("Write me at a.b@example.com or +7 700 000 00 00. We had 300 users, 40% growth in 2023.")
    assert "[EMAIL]" in out and "[PHONE]" in out
    assert "300 users" in out and "40%" in out and "2023" in out


def test_normalize_whitespace_fixes_doubled_spaces():
    assert normalize_whitespace("Анализ  оттока  клиентов \n\n\n\nSQL") == "Анализ оттока клиентов\n\nSQL"


# ---------------------------------------------------------------- upload endpoint
@pytest.mark.parametrize("pdf,lang,personal", [(EN_PDF, "en", PERSONAL_EN), (RU_PDF, "ru", PERSONAL_RU)])
def test_upload_extracts_masks_and_builds_profile(client, pdf, lang, personal):
    r = upload(client, pdf)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["language"] == lang and body["pages"] == 1 and body["is_mock"] is True
    assert {"email", "phone", "link"} <= set(body["pii_found"])
    stored = json.dumps(body, ensure_ascii=False)
    for secret in personal:
        assert secret not in stored, secret
    assert len(body["profile"]["projects"]) == 2 and "Python" in body["profile"]["skills"]
    assert client.get(f"/resumes/{body['id']}").json() == body


def test_upload_never_stores_the_pdf_or_personal_data(client, db_url):
    rid = upload(client, EN_PDF).json()["id"]
    import sqlite3

    con = sqlite3.connect(db_url.removeprefix("sqlite:///"))
    row = con.execute("select masked_text, profile_json from resume where id=?", (rid,)).fetchone()
    con.close()
    assert "%PDF" not in row[0]
    for secret in PERSONAL_EN:
        assert secret not in row[0] and secret not in row[1]


@pytest.mark.parametrize(
    "data,name,status,code",
    [
        (b"hello, not a pdf" * 20, "cv.pdf", 415, "UNSUPPORTED_MEDIA_TYPE"),
        (EN_PDF, "cv.docx", 415, "UNSUPPORTED_MEDIA_TYPE"),
        (b"%PDF-1.7 broken" * 10, "cv.pdf", 415, "UNSUPPORTED_MEDIA_TYPE"),
        (b"%PDF-" + b"0" * MAX_BYTES, "cv.pdf", 413, "FILE_TOO_LARGE"),
        (blank_pdf(5), "cv.pdf", 422, "RESUME_TOO_LONG"),
        (blank_pdf(1), "cv.pdf", 422, "RESUME_NO_TEXT"),
    ],
)
def test_upload_rejects_bad_files_and_saves_nothing(client, db_url, data, name, status, code):
    r = upload(client, data, name=name)
    assert r.status_code == status, r.text
    assert r.json()["code"] == code
    import sqlite3

    con = sqlite3.connect(db_url.removeprefix("sqlite:///"))
    assert con.execute("select count(*) from resume").fetchone()[0] == 0
    con.close()


def test_upload_requires_a_file(client):
    r = client.post("/resumes")
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
    assert isinstance(r.json()["detail"], list)  # FastAPI list format kept for v1 clients


# ---------------------------------------------------------------- personalised sessions
def test_session_with_resume_has_personal_questions(client):
    rid = upload(client, EN_PDF).json()["id"]
    s = client.post("/sessions", json={"role": "python_developer", "num_questions": 7, "resume_id": rid})
    assert s.status_code == 201, s.text
    s = s.json()
    assert s["resume_id"] == rid and s["max_follow_ups"] == 3 and s["follow_ups_used"] == 0
    personal = [q for q in s["questions"] if q["source"] == "resume"]
    assert len(personal) >= 4  # ceil(7 / 2)
    refs = {q["project_ref"] for q in personal} - {None}
    assert refs == {"Campus Events Bot", "Library API"}
    assert any("Campus Events Bot" in q["text"] for q in personal)
    assert all(q["kind"] == "base" for q in s["questions"])
    assert s["current_question_id"] == s["questions"][0]["id"]


def test_session_without_resume_still_works(client):
    s = client.post("/sessions", json={"role": "data_analyst", "language": "ru"}).json()
    assert s["resume_id"] is None and len(s["questions"]) == 7
    assert {q["source"] for q in s["questions"]} == {"general"}


def test_unknown_resume_is_404_with_code(client):
    r = client.post("/sessions", json={"role": "data_analyst", "resume_id": 999})
    assert r.status_code == 404 and r.json() == {"detail": "resume not found", "code": "NOT_FOUND"}
    assert client.get("/sessions").json() == []


def test_delete_resume_keeps_sessions(client):
    rid = upload(client, RU_PDF).json()["id"]
    sid = client.post("/sessions", json={"role": "data_analyst", "language": "ru", "resume_id": rid}).json()["id"]
    assert client.delete(f"/resumes/{rid}").status_code == 204
    assert client.get(f"/resumes/{rid}").status_code == 404
    s = client.get(f"/sessions/{sid}").json()
    assert s["resume_id"] is None and len(s["questions"]) == 7
    assert any(q["source"] == "resume" for q in s["questions"])  # already-generated questions stay
    assert client.delete(f"/resumes/{rid}").status_code == 404
