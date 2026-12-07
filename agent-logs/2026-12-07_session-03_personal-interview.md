# Agent session 03 — 2026-12-07 — Personalised text interview (resume, follow-ups)

- **Tool:** Claude Code (Claude desktop app, Code tab), model Claude Opus 5.5
- **Operator:** project team (repository owner's machine, Windows 11)
- **Date:** 2026-12-07 (late evening, UTC+5), same working copy as session 02
- **Working copy:** `AI-coach` folder, local branch `docs/plan-v2`. **Nothing was committed or pushed.**

## How this log was produced (read first)
Written by the agent at the end of the task from its own tool history. Outputs are quoted from
what the tools returned; saved outputs are in
[`2026-12-07_session-03_evidence/`](2026-12-07_session-03_evidence/). The session's context was
compacted once in the middle (long session); work continued from the compacted summary plus the
files on disk. The raw transcript stays on the operator's machine (local paths, account details).

## Task (prompt summary)
Start the personalised text interview: PDF resume upload with local text extraction; anonymise
before Groq (fictional CVs only); personal questions from skills/projects; adaptive follow-ups
with a limit; interview still possible without a resume; fix invented facts in improved answers
and the "our company" mention; tests + main scenario on mock and Groq. Follow the agreed API
contract (justify changes first). Do not change rubric, design, voice, history; do not delete
data; no commit/push. Report with test results, an adaptive-dialogue example and real token usage.

## What was done
- **Fixtures:** `backend/tests/fixtures/make_resume_fixtures.py` (fpdf2, not a project dependency)
  generated two fictional one-page CVs (EN "Jordan Example", RU "Иван Примеров") with fake
  contacts, a fake IIN and dates, so masking can be tested.
- **Data model + migration** (`models.py`, `db.py`): `Resume` table; additive columns on
  `interviewsession` and `question`; backup → one-transaction `ALTER TABLE ADD COLUMN` → stop on error.
- **`app/resume.py`:** PDF checks (magic bytes, extension, 2 MB, 4 pages, encrypted, no text),
  `pypdf` extraction, whitespace normalisation (pypdf doubled spaces in the RU PDF), PII masking,
  6 000-char cap; light contact masking for answers.
- **`app/llm.py`:** `extract_profile`; `generate_questions(..., profile)` with ≥ ceil(n/2)
  resume questions (checked, one retry), `project_ref` cleaned against the profile; `Evaluation.follow_up`;
  prompt rules (no "our company"/employers, grounded improved answers with placeholders, no Markdown);
  `ground_improved_answer` (Markdown strip, numbers not in answer/question → `[number]`); strict
  JSON schemas for Groq; mock equivalents.
- **`app/interview_engine.py`:** session creation with/without resume, answer submission,
  deterministic follow-up rules (base question only, weakest score ≤ 3, one per question, ≤ 3 per
  session, no duplicates; v1 sessions get 0), `AppError` codes.
- **API (`main.py`, `schemas.py`):** `POST/GET/DELETE /resumes`; `resume_id` on sessions; new
  question/session fields; answer response = v1 `AnswerOut` + `follow_up`, `next_question_id`,
  `progress` (contract change justified in DECISIONS D9 and API_CONTRACT); `code` on all errors.
- **Frontend:** one logic change in `App.jsx` `submit`: if a follow-up was inserted, re-read the
  session. No visual change; upload UI not built (design frozen).
- **Docs:** API_CONTRACT (status + change), ARCHITECTURE §5/§6, README, DECISIONS D9, CLAUDE.md.
- **Deps:** `python-multipart==0.0.34`, `pypdf==7.3.0` in `requirements.txt`.

## Problems found and fixed during the session (real)
1. `test_full_flow` and a Groq schema test failed after the change — expected (weak answer now
   gets a follow-up; strict schema gained `follow_up`); tests updated explicitly.
2. **Backup silently skipped:** the new migration test showed `backup: None`. `str(engine.url)`
   percent-escapes `C:` in the path, so the file was "not found". Fixed with `engine.url.database`.
3. **Non-atomic migration:** a failing ALTER left earlier ALTERs applied, because Python's sqlite3
   driver auto-commits DDL. Fixed with an explicit `BEGIN … COMMIT/ROLLBACK`.
4. My own test expectation (masked `Email:` line) was wrong; URL regex swallowed trailing commas — fixed.
5. **Live Groq run 1 (28/30):** `next_question_id` pointed to a skipped earlier question instead of
   the inserted follow-up → semantics changed to "next unanswered after the answered question,
   wrapping"; test added. The second failure was my scenario: the canned "strong" answer did not
   fit the generated question (Groq scored it 3/3/2 and correctly asked a follow-up); the check now
   compares with the weak answer instead.
6. **Invented details in `improved_answer`** (run 1: full table schemas, Excel functions, "repository
   pattern" for vague answers). Prompt tightened to use placeholders instead of example details;
   run 2 used `[tables and constraints you created]`, `[functions you used]`, but still added
   "Alembic migrations" once. Numbers are grounded deterministically; other details are not.
7. **Tests touched the developer DB:** `app/main.py` builds `app = create_app()` at import, and the
   tests import it without overriding `DATABASE_URL`, so every pytest run (also before this task)
   opened `backend/data/interview_coach.db`. That file was created today at 22:50 by a test run and
   has 0 rows; it got the v2 columns during the first test run of this task (before fix 2, so
   without a backup). No data existed, nothing was lost. Fixed: `conftest.py` sets a temporary
   `DATABASE_URL` before the import; verified the file's LastWriteTime no longer changes.

## Verification (executed)
- `pytest` (backend): **100 passed** — [`pytest_backend.txt`](2026-12-07_session-03_evidence/pytest_backend.txt)
  (was 57; new files `test_resume.py`, `test_followups.py`, `test_migration.py`, `test_personalization.py`).
- `pytest eval`: **3 passed**. `npm run build`: OK (in a scratch clone with the same `src/`).
- Live mock, API end to end (EN + RU): **30/30** checks — `live_mock_en_ru.json`.
- Live Groq run 1 (EN + RU): **28/30**, 9 LLM calls, **11 455 tokens** (7 730 prompt + 3 725
  completion, 957 reasoning); two 429s absorbed by the SDK retry — `live_groq_run1_*`.
- Live Groq run 2 (EN, after fixes): **16/16**, 5 LLM calls, **6 342 tokens** — `live_groq_run2_*`.
- Total live Groq usage this task: **14 calls, 17 797 tokens**, free plan, fictional data only.
  Per call: profile ≈ 974–1 008, personalised questions ≈ 1 162–1 488, grading ≈ 1 291–1 476 tokens;
  latency 0.9–2.0 s without rate-limit waits.
- Evidence scanned for key prefixes, local paths and account names: none found.

## Not done / open
- Upload screen, follow-up badge and masked-preview confirmation in the UI (design step).
- Contract change needs the frontend developer's approval (API_CONTRACT marks it as proposed).
- Invented non-numeric details in `improved_answer` are reduced, not eliminated; to be measured in eval.
- `mode`, `/meta`, four IT professions, voice, recommendations, progress chart.
