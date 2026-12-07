# AI Interview Coach

Mock-interview practice for university students and junior applicants. Pick a role, language
and level, answer 6–8 interview questions in text, and get rubric-based AI scoring
(**Relevance**, **Structure (STAR)**, **Specificity**, 1–5) with personalised feedback, an
improved answer and the single most important fix. Finish to get a summary report; past
interviews are saved in a history view.

> Status (2026-11-16 checkpoint): first working version. The full flow is verified in **mock
> mode**. Real-AI mode (Anthropic/OpenAI) is implemented but **not yet verified live** because no
> API key was configured. See [CHECKPOINT_2026-11-16.md](CHECKPOINT_2026-11-16.md).

## Features implemented
- Role (Data Analyst / Marketing Intern / Python Developer), language (English / Russian), level (Intern / Junior), 6–8 questions
- AI question generation and AI answer grading, both through `backend/app/llm.py`, with strict JSON validation
- Evaluation card: three scores, feedback, improved answer, top fix
- Finish interview → summary (criterion averages, overall, strongest/weakest criterion, priority fixes)
- SQLite persistence and interview history
- Mock provider for offline, repeatable development and tests (clearly labelled in API and UI)
- v2 (API, Dec 7): PDF resume upload with local text extraction and PII masking → personalised
  questions from the candidate's projects and skills; adaptive follow-up questions (max 3 per
  session); interviews without a resume work as before. The upload screen is not in the UI yet
  (design changes are scheduled separately).
- v2 (API, Dec 8): `mode` = `training` (evaluation after every answer, retry allowed) or
  `simulation` (no scores or feedback on any endpoint until finish, one answer per question);
  the final report adds up to 3 personal recommendations. The current UI starts training sessions;
  a mode switch is part of the design step.

## Tech stack
React 19 · Vite 8 · Tailwind CSS 4 · Python 3.11+ (tested on 3.13) · FastAPI · SQLModel/SQLite · Pydantic v2 · pytest · Playwright (optional UI smoke test)

## Prerequisites
- Python 3.11+ and Node.js 20+ (tested with Node 22)
- For real AI: an Anthropic **or** OpenAI API key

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

## Using the MVP
1. Open http://localhost:5173. The header shows `MOCK MODE — not real AI` or `AI: anthropic/openai`.
2. Choose role, language, level and number of questions → **Start interview**.
3. Type an answer → **Submit answer** → read the evaluation card. Use **Next question →** or the numbered buttons.
4. **Finish interview** (enabled after ≥ 1 answer) → summary report.
5. **History** shows saved interviews; **Open** reopens one.

## API
| method | path | purpose |
|---|---|---|
| GET | `/health` | provider status (`is_mock`, `llm_ready`) |
| POST | `/resumes` | multipart `file` (PDF ≤ 2 MB, ≤ 4 pages), optional `language` → masked preview, PII kinds found, skills/projects profile |
| GET / DELETE | `/resumes/{id}` | read / delete the stored masked resume (sessions keep their questions) |
| POST | `/sessions` | `{role, language, level, num_questions, resume_id?, mode?}` → session with generated questions (`mode`: `training` default, or `simulation`) |
| GET | `/sessions` | history |
| GET | `/sessions/{id}` | session with questions, answers, evaluations, summary |
| POST | `/questions/{id}/answers` | `{text}` → evaluation + `follow_up` (inserted question or `null`), `next_question_id`, `progress` (re-submitting replaces the attempt) |
| POST | `/sessions/{id}/finish` | finish: summary + recommendations, reveals simulation evaluations (idempotent) |

All errors are `{"detail", "code"}`: 404 `NOT_FOUND` · 409 `SESSION_FINISHED` / `REANSWER_NOT_ALLOWED` (simulation) · 400 `NOTHING_ANSWERED` ·
422 `VALIDATION_ERROR` (FastAPI list in `detail`) · resumes: 413 `FILE_TOO_LARGE`, 415
`UNSUPPORTED_MEDIA_TYPE`, 422 `RESUME_NO_TEXT` / `RESUME_TOO_LONG`. AI errors return `{"detail", "code"}`: 429 `AI_RATE_LIMITED` (+ `Retry-After`,
`retry_after_seconds`) · 502 `AI_BAD_OUTPUT` / `AI_UPSTREAM_ERROR` · 503 `AI_NOT_CONFIGURED`
(missing, placeholder or rejected key) · 504 `AI_TIMEOUT`.

## Tests
```bash
cd backend && python -m pytest -q          # API flow, validation, persistence, LLM parsing (mock / fake providers)
cd .. && python -m pytest eval -q          # evaluation metric tests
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
- **Mock mode** (default): deterministic heuristics (keyword/STAR/number detection) and a static
  question bank. It exists for tests and offline demos. **It is not AI**, every mock output is
  labelled, and mock results are never evidence of AI quality.

## AI evaluation
See [eval/README.md](eval/README.md): rubric, human-label dataset format, metrics
(target: all criteria within ±1 of human ratings on ≥ 80% of answers; stable repeated scores),
and the `eval/run_eval.py` harness. **No evaluation has been run yet.**

## Known limitations
- Live AI verified with Groq (free plan, fictional data) on 2026-12-07; see `agent-logs/`.
- No authentication — local single-user demo only; do not deploy publicly as-is.
- UI labels are English only; questions and feedback follow the selected language.
- Only the latest attempt per question is stored.
- Resume masking is heuristic (contacts, links, IDs, dates, labelled fields, the name on the first
  line). Upload anonymised CVs; scanned PDFs are rejected (no OCR).
- `improved_answer` numbers are checked against the candidate's answer; invented *details*
  (tools, patterns) are only reduced by the prompt, not removed. For fact-free answers the model
  is asked for a fill-in outline instead of a story (verified live on 4 RU cases, Dec 8).

## Project docs
[PLAN.md](PLAN.md) · [DECISIONS.md](DECISIONS.md) · [CLAUDE.md](CLAUDE.md) / [AGENTS.md](AGENTS.md) ·
[agent-logs/](agent-logs/) · [CHECKPOINT_2026-11-16.md](CHECKPOINT_2026-11-16.md)
