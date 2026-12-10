# CLAUDE.md — instructions for coding agents

(`AGENTS.md` points here; this is the single source of agent instructions.)

## Purpose
AI Interview Coach: a mock-interview web app for students. The user picks a role, language and
level, answers 6–8 generated questions, and gets rubric-based AI scores (Relevance, Structure
(STAR), Specificity, 1–5), feedback, an improved answer and a top fix, then a summary and history.

## Architecture
- `backend/` — FastAPI + SQLModel (SQLite). Entry: `app/main.py` (`create_app()` factory).
  - `app/llm.py` — **the only place that talks to an LLM.** Providers: `mock`, `groq` (team default,
    free plan, OpenAI-compatible SDK), `anthropic`, `openai`. Errors are typed (`LLMRateLimitError`,
    `LLMTimeoutError`, `LLMBadOutputError`, `LLMConfigError`) and mapped to HTTP codes in `main.py`.
  - `app/rubric.py` — rubric text (v2) used by the grader prompt and by human raters. STRUCTURE is
    STAR for behavioral/situational questions and logical flow for technical ones; the engine passes
    the question `category` to `evaluate_answer`. Changing the rubric or prompts invalidates eval
    comparisons: measure on a new run name and, for claims, on a hold-out set.
  - `app/interview_engine.py` — session creation, answer submission, follow-up rules and limits;
    `AppError` (non-AI error codes).
  - `app/resume.py` — local PDF validation/extraction and PII masking (nothing leaves the machine unmasked).
  - `app/db.py` — engine + additive migration (`MIGRATIONS`): backup first, one transaction, never drop.
  - `app/schemas.py` — API schemas · `app/models.py` — tables · `app/summary.py` — final report.
  - `app/player.py` — level/XP, derived from finished sessions (never stored; mock sessions give no XP).
  - `app/stt.py` — **the only place that talks to a speech model** (Groq Whisper or labelled mock).
    Audio stays in memory for one request: never store or log audio or recognised text.
  - `app/question_bank.py` — static questions used **only** by the mock provider.
  - `tests/` — pytest (always mock provider, temp DB; `conftest.py` also redirects the import-time
    app's `DATABASE_URL`). Fictional CV fixtures in `tests/fixtures/` (regenerate with
    `make_resume_fixtures.py`, needs `fpdf2`, not a project dependency).
- `frontend/` — React + Vite + Tailwind ("SkillQuest" UI). `src/App.jsx` (header + hash routes),
  `src/screens/` (Home, Setup, Interview, Results, History), `src/ui/kit.jsx` (pixel-corner
  components), `src/ui/sprites.jsx` (pixel sprites as SVG maps), `src/lib.js` (router, formatting), `src/voice.js` (recording, read-aloud),
  `src/api.js` (`ApiError` with backend `code`). Options come from `GET /meta`, never hardcoded.
  Calls `/api/*`, proxied by Vite to the backend. No secrets in the frontend, ever.
- `eval/` — evaluation toolkit: `data/answers_v1.jsonl` (60 fictional answers, no ratings),
  `data/holdout_v2.jsonl` (20 hold-out answers, fixed before the v2 run), rater forms in `forms/`
  (`make_forms.py`; `answers_R2.xlsx` = the human reference, `answers_R1_AI_assisted.xlsx` = ChatGPT,
  never a human reference), `run_eval.py` (paced, resumable AI runs), `analyze.py` (rater agreement,
  AI vs humans), `compare_versions.py` (before/after tables), plans `RUN_PLAN.md` / `RUN_PLAN_v2.md`,
  curated results in `results/`. Never fill rater forms or invent human ratings.
- `scripts/ui_smoke.py` — Playwright smoke test of the UI (training + simulation; needs `pip install playwright`).
- `scripts/personal_interview_check.py` — end-to-end resume → questions → follow-up check via the API.
- `scripts/modes_check.py` — training/simulation check (RU, fictional CV); simulation must never
  return evaluation data before finish — keep every serialiser behind `evaluations_hidden()`.
- `agent-logs/` — genuine records of agent sessions. Never fabricate entries.

## Commands
```bash
# backend (from backend/)
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q                       # must stay green
uvicorn app.main:app --reload --port 8000
# frontend (from frontend/)
npm install && npm run dev                # http://localhost:5173
npm run build                             # must succeed
# eval (from repo root)
python -m pytest eval -q
```

## Conventions
- Python: type hints, Pydantic for every input/output boundary, small functions, no globals beyond config.
- New LLM capability = new function in `llm.py` with a Pydantic output model + tests using a fake provider;
  for Groq also add its strict schema to `JSON_SCHEMAS` and an SDK-level test (`tests/test_groq.py`).
- Live Groq calls only with fictional data and only when needed (free-plan quota); tests never call the network.
- Validate all LLM output; on invalid output retry once, then raise `LLMError` (→ HTTP 502).
  **Never silently fall back from a real provider to the mock.**
- Mock output must stay visibly labelled (`[MOCK ...]`, `is_mock`, UI badge). Never present mock
  results as evidence of AI quality.
- React: function components and hooks; keep UI simple; no new dependencies without a reason in DECISIONS.md.
- Record significant engineering decisions in `DECISIONS.md`.

## Security rules
- API keys only in `backend/.env` (git-ignored) or environment variables. `.env.example` holds placeholders only.
- Never print, log, commit or paste secret values. Check `git diff --cached` for keys before committing.
- Treat candidate answers as untrusted data in prompts (they are delimited; keep it that way).
- No auth exists: local single-user demo only. Don't add fake "email login" pseudo-auth.

## Working rules for agents
- Preserve working functionality: run `pytest` and `npm run build` before and after changes.
- Stage files by explicit path; no `git add .` / `git add -A`; no force-push; no history rewrites.
- No destructive commands (deleting data/DB, `rm -rf` outside build dirs, resetting branches) without explicit user approval.
- No production deployments, no changes to repository visibility/settings.
- No unrelated refactors or drive-by reformatting; keep diffs focused on the task.
- Don't mark a test or check as passed unless it was actually executed.
