# AI Interview Coach — SkillQuest

Mock-interview practice for IT students applying for Intern / Junior roles. Pick a profession,
level and language, optionally upload an anonymised PDF resume, answer 6–8 generated questions by
text or voice, get adaptive follow-up questions and rubric-based AI scoring (**Relevance**,
**Structure**, **Specificity**, 1–5) with feedback, an improved answer and the most important fix.
Finish for a report with personal recommendations; history, a progress chart, XP and levels track
your practice. Pixel "cyber RPG" UI.

> **Status (2026-12-13, code freeze, release v1.0):** full journey works with real AI on the
> Groq free plan ($0) and in a labelled mock mode. AI evaluation against a human rater:
> [eval/results/v1-groq/REPORT.md](eval/results/v1-groq/REPORT.md) (v1, complete) and
> [eval/results/v2-groq/REPORT.md](eval/results/v2-groq/REPORT.md) (after fixes; **partial** — 54 of
> 60 answers re-graded, hold-out set not run). Criteria checklist: [docs/FINAL_AUDIT.md](docs/FINAL_AUDIT.md). The Nov 16 checkpoint is
> described in [CHECKPOINT_2026-11-16.md](CHECKPOINT_2026-11-16.md).

## Quick start (mock mode, no key needed)
```bash
cd backend && python -m venv .venv && .venv\Scripts\activate   # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt && copy .env.example .env      # macOS/Linux: cp
uvicorn app.main:app --port 8000
# second terminal
cd frontend && npm install && npm run dev                      # open http://localhost:5173
```
For real AI put `LLM_PROVIDER=groq` and your free `GROQ_API_KEY` into `backend/.env` and restart.

## Features implemented
- Profession (Python Developer / Data Analyst / Frontend Developer / QA Engineer; old v1
  Marketing Intern sessions stay readable in History but cannot be started anew), language (English / Russian), level (Intern / Junior), 6–8 questions
- AI question generation and AI answer grading, both through `backend/app/llm.py`, with strict JSON validation
- Evaluation card: three scores, feedback, improved answer, top fix
- Finish interview → summary (criterion averages, overall, strongest/weakest criterion, priority fixes)
- SQLite persistence and interview history
- Mock provider for offline, repeatable development and tests (clearly labelled in API and UI)
- v2 (API, Dec 7): PDF resume upload with local text extraction and PII masking → personalised
  questions from the candidate's projects and skills; adaptive follow-up questions (max 3 per
  session); interviews without a resume work as before.
- v2 (API, Dec 8): `mode` = `training` (evaluation after every answer, retry allowed) or
  `simulation` (no scores or feedback on any endpoint until finish, one answer per question);
  the final report adds up to 3 personal recommendations.
- SkillQuest UI (Dec 8): pixel-RPG look; Home with your level and XP (start at Level 1, finished
  training +50 XP, finished boss interview +100 XP, a level per 200 XP; mock-graded interviews
  don't count) and two modes,
  **Training Ground** and **Boss Interview**; setup with resume upload (masked preview); interview
  screen with the pixel interviewer and follow-ups marked in the progress bar; results with
  recommendations and an answer-by-answer breakdown; history with a progress chart.
- Voice answers (Dec 8): **Text / Voice** switch on the interview screen; record up to 2 minutes,
  Groq Whisper (`whisper-large-v3`, free plan) recognises English or Russian, you edit the text and
  send it. Questions can be read aloud by the browser's own voices. Audio is never stored.
- AI v2 (Dec 10, after Evaluation v1): technical answers are judged as explanations (no STAR
  required), factually wrong explanations are capped, questions follow Intern/Junior level rules,
  avoid coding tasks and questions from your recent interviews, and recommendations cite only
  answers that really show the problem (DECISIONS D15).

## Tech stack
React 19 · Vite 8 · Tailwind CSS 4 · Python 3.11+ (tested on 3.13) · FastAPI · SQLModel/SQLite · Pydantic v2 · pytest · Playwright (optional UI smoke test)

## Prerequisites
- Python 3.11+ (tested on 3.13) and Node.js 20+ (tested with Node 22 and 24)
- For real AI: a free Groq API key (console.groq.com). Anthropic/OpenAI providers exist in code
  but are not used by the team (see DECISIONS D8).

## Backend setup
```bash
cd backend
python -m venv .venv
# macOS/Linux:  source .venv/bin/activate
# Windows:      .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env          # Windows: copy .env.example .env
```

### Environment variables (`backend/.env`, git-ignored)
| variable | meaning |
|---|---|
| `LLM_PROVIDER` | `mock` (default), `groq` (the team's real provider, free plan), `anthropic` or `openai` |
| `GROQ_API_KEY`, `GROQ_MODEL` | for `groq`; model default `openai/gpt-oss-120b`. Optional: `GROQ_RESPONSE_FORMAT` (`json_schema`/`json_object`), `GROQ_REASONING_EFFORT` (`low`), `GROQ_MAX_COMPLETION_TOKENS` (4096) |
| `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES` | per-request timeout (60) and SDK retries (1) |
| `MAX_FOLLOW_UPS` | adaptive follow-up questions per new session, 0–3 (default 3) |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | for `anthropic` |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | for `openai` |
| `DATABASE_URL` | optional; default `sqlite:///backend/data/interview_coach.db` |
| `CORS_ORIGINS` | default `http://localhost:5173,http://127.0.0.1:5173` |

Keys live only on the backend. Never commit `.env`.

### Database
No manual step: tables are created automatically on backend start in `backend/data/interview_coach.db`.
Delete that file to reset local data.

### Run
```bash
cd backend
uvicorn app.main:app --reload --port 8000
# check: http://127.0.0.1:8000/health   API docs: http://127.0.0.1:8000/docs
```

## Frontend setup
```bash
cd frontend
npm install
npm run dev        # http://localhost:5173  (proxies /api -> http://127.0.0.1:8000)
```

## Using the app
1. Open http://localhost:5173 (on Windows use `localhost`, Vite may bind only to IPv6). A yellow
   **Mock AI** badge means the backend runs the mock provider, not a real model.
2. Pick **Training Ground** (feedback after each answer, retries allowed) or **Boss Interview**
   (one try per question, scores only at the end).
3. Choose profession, level, interview language, number of questions; optionally add a PDF resume
   (contacts are masked before anything reaches the AI; "What the AI sees" shows the masked text).
4. Answer (Ctrl+Enter sends), or switch to **Voice**: **Record**, speak, **Stop**, check and edit
   the recognised text, then send it. The speaker icon reads the question aloud. In training read the score, the fix and a stronger version, then
   **Try this one again** or **Next question**. Follow-up questions appear as short segments.
5. Finish (or **Finish early** after one answer) → results: overall score, three skills,
   recommendations, answer-by-answer breakdown. **History** shows the progress chart and all
   interviews; unfinished ones can be continued.

## API
| method | path | purpose |
|---|---|---|
| GET | `/health` | provider status (`is_mock`, `llm_ready`, `stt_provider`, `stt_ready`) |
| GET | `/meta` | professions, levels, languages, modes and limits the UI may offer |
| GET | `/progress` | finished real (non-mock) sessions as chart points, `latest_vs_first`, `player` (level, XP) |
| POST | `/resumes` | multipart `file` (PDF ≤ 2 MB, ≤ 4 pages), optional `language` → masked preview, PII kinds found, skills/projects profile |
| GET / DELETE | `/resumes/{id}` | read / delete the stored masked resume (sessions keep their questions) |
| POST | `/sessions` | `{role, language, level, num_questions, resume_id?, mode?}` → session with generated questions (`mode`: `training` default, or `simulation`) |
| GET | `/sessions` | history |
| GET | `/sessions/{id}` | session with questions, answers, evaluations, summary |
| POST | `/transcriptions` | multipart `file` (recording ≤ 2 min, ≤ 10 MB), `language`, optional `question_id` → recognised `text` (nothing stored) |
| POST | `/questions/{id}/answers` | `{text, input_type?}` (`text` default, or `voice`) → evaluation + `follow_up` (inserted question or `null`), `next_question_id`, `progress` (re-submitting replaces the attempt) |
| POST | `/sessions/{id}/finish` | finish: summary + recommendations, reveals simulation evaluations (idempotent) |

All errors are `{"detail", "code"}`: 404 `NOT_FOUND` · 409 `SESSION_FINISHED` / `REANSWER_NOT_ALLOWED` (simulation) · 400 `NOTHING_ANSWERED` ·
422 `VALIDATION_ERROR` (FastAPI list in `detail`) · resumes: 413 `FILE_TOO_LARGE`, 415
`UNSUPPORTED_MEDIA_TYPE`, 422 `RESUME_NO_TEXT` / `RESUME_TOO_LONG` · audio: 413 `FILE_TOO_LARGE` /
`AUDIO_TOO_LONG`, 415 `UNSUPPORTED_MEDIA_TYPE`, 422 `EMPTY_AUDIO` / `NO_SPEECH`. AI errors return `{"detail", "code"}`: 429 `AI_RATE_LIMITED` (+ `Retry-After`,
`retry_after_seconds`) · 502 `AI_BAD_OUTPUT` / `AI_UPSTREAM_ERROR` · 503 `AI_NOT_CONFIGURED`
(missing, placeholder or rejected key) · 504 `AI_TIMEOUT`.

## Tests
```bash
cd backend && python -m pytest -q          # 168 tests: API flow, modes, resume, voice, Groq SDK, AI v2 regressions
cd .. && python -m pytest eval -q          # 16 tests: metrics, forms, runner, analysis
cd frontend && npm run build               # frontend compiles
# optional UI smoke test (needs both servers running and `pip install playwright`):
python scripts/ui_smoke.py
# optional end-to-end personalised interview through the HTTP API (fictional CVs; backend running
# with a temporary DATABASE_URL; works with LLM_PROVIDER=mock or groq):
python scripts/personal_interview_check.py --out result.json
python scripts/modes_check.py --out modes.json          # training + simulation, Russian, fictional CV
```
Tests never touch `backend/data/interview_coach.db`: `tests/conftest.py` points `DATABASE_URL` at a
temporary file before `app.main` is imported.

## Real AI vs mock mode
- **Real mode** (`LLM_PROVIDER=groq|anthropic|openai` + key): questions are generated and answers graded
  by the LLM with the rubric in `backend/app/rubric.py`. Output is validated; invalid output is
  retried once, then the API returns 502. There is no silent fallback to mock.
- **Groq (team default, $0 budget):** put `LLM_PROVIDER=groq` and your `GROQ_API_KEY` in
  `backend/.env`, restart the backend; `/health` must show `"llm_provider":"groq","llm_ready":true`.
  Quick live check (6 requests, fictional data): `python scripts/groq_live_check.py`.
  Free-plan limits are per account and per model — check the Groq console *Limits* page; use mock
  mode for UI work to save quota.
- **Voice:** with `LLM_PROVIDER=groq` speech recognition uses Groq Whisper with the same key
  (`STT_PROVIDER` / `GROQ_STT_MODEL` override it). Free plan: 20 requests/min, 2 000/day,
  2 hours of audio per hour and 8 per day; every request is billed as at least 10 s. Recording
  needs `localhost` or https and microphone permission.
- **Mock mode** (default): deterministic heuristics (keyword/STAR/number detection) and a static
  question bank. It exists for tests and offline demos. **It is not AI**, every mock output is
  labelled, and mock results are never evidence of AI quality.

## AI evaluation
See [eval/README.md](eval/README.md). 60 fictional answers (4 IT professions × RU/EN, weak/medium/
strong) rated blind by one team member (the human reference) and, separately, with ChatGPT (reported
as another AI, never as a human). Target: all three criteria within ±1 of the human on ≥ 80% of
answers; stability: spread ≤ 1 over 3 repeats on ≥ 95%.
- **v1** (Dec 10): Groq 0.817 (49/60) within ±1; technical answers only 0.63 (STAR applied to
  explanations); stability 0.95. [Report](eval/results/v1-groq/REPORT.md).
- **v2** (Dec 10, **partial**): 54 of the same 60 answers re-graded after the fixes — 0.907 (49/54)
  vs 0.833 for v1 on the same 54; technical answers 0.65 → 0.94; situational 0.93 → 0.79 (worse).
  This is the set the fixes were based on, so it is **not an independent check**. The 20-answer
  hold-out set, v2 recommendations and v2 stability were not run before the code freeze (free-plan
  token quota). [Report](eval/results/v2-groq/REPORT.md), [plan](eval/RUN_PLAN_v2.md).

## Known limitations
- Live AI verified with Groq (free plan, fictional data) since 2026-12-07; see `agent-logs/`.
- Groq free plan: ~200K tokens/day for `gpt-oss-120b` (refills continuously), 8K tokens/min; one
  graded answer costs ~1.8K tokens, so a heavy day of practice or evaluation can hit 429
  (the app shows a retry message; nothing is lost).
- AI evaluation has one human rater only; the v2 evaluation is partial and has no independent
  (hold-out) result yet.
- No authentication — local single-user demo only; do not deploy publicly as-is.
- UI labels are English only; questions and feedback follow the selected language.
- Only the latest attempt per question is stored.
- Voice: checked with synthetic speech (Windows voices) through Chrome's fake microphone, not with
  a real person's voice or accent; Safari/iOS recording (mp4) is supported in code but not tested.
  Reading aloud depends on the voices installed in the browser/OS.
- Resume masking is heuristic (contacts, links, IDs, dates, labelled fields, the name on the first
  line). Upload anonymised CVs; scanned PDFs are rejected (no OCR).
- `improved_answer` numbers are checked against the candidate's answer; invented *details*
  (tools, patterns) are only reduced by the prompt, not removed. For fact-free answers the model
  is asked for a fill-in outline instead of a story (verified live on 4 RU cases, Dec 8).

## Project docs
[PLAN.md](PLAN.md) · [DECISIONS.md](DECISIONS.md) · [REFLECTION.md](REFLECTION.md) ·
[CLAUDE.md](CLAUDE.md) / [AGENTS.md](AGENTS.md) · [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) ·
[docs/API_CONTRACT.md](docs/API_CONTRACT.md) · [docs/FINAL_AUDIT.md](docs/FINAL_AUDIT.md) ·
[docs/DEFENSE.md](docs/DEFENSE.md) · [agent-logs/](agent-logs/README.md) ·
[CHECKPOINT_2026-11-16.md](CHECKPOINT_2026-11-16.md)
