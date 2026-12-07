# Agent session 02 — 2026-12-07 — Audit, concept v2 plan, Groq integration

- **Tool:** Claude Code (Claude desktop app, Code tab), model Claude Opus 5.5
- **Operator:** project team (repository owner's machine, Windows 11)
- **Date:** 2026-12-07 (evening, UTC+5)
- **Working copy:** `AI-coach` folder on the operator's machine, fresh clone of
  `checkpoint/2026-11-16`, local branch `docs/plan-v2`. **Nothing was committed or pushed.**

## How this log was produced (read first)
Written by the agent at the end of the session from its own tool history. Command outputs are
quoted from what the tools returned; saved outputs are in
[`2026-12-07_session-02_evidence/`](2026-12-07_session-02_evidence/). The raw Claude Code transcript
exists only on the operator's machine (it contains local paths and account details), so it is not
copied here; it can be exported from the Claude app and reviewed before adding.

## Task 1 — read-only technical audit (no changes allowed)
Prompt summary: audit the repository (git, architecture, run backend/frontend, tests, build, AI
providers without revealing keys, evaluation, security, docs, agent logs), propose a split for two
developers. No commits, pushes or paid API calls.

Actions and real results:
- `AI-coach` folder was empty and not a git repo → cloned into a temporary folder. One branch, one
  commit `97ef341` (Nov 16), single author; no commits since the checkpoint.
- Installed backend deps (Python 3.13.15) and frontend deps (`npm ci`: 35 packages, `npm audit`: 0
  vulnerabilities). `pytest`: **22 passed**; `pytest eval`: **3 passed**; `npm run build`: OK.
- Started uvicorn and Vite. First API probe failed: on Windows Vite listened only on `[::1]:5173`,
  so `127.0.0.1:5173` hung → repeated via `localhost:5173`: create (RU, 6 questions) → answer →
  finish → history → 404/409/422 all as expected; CORS refused a foreign origin.
- UI driven in the built-in browser: setup → answer → evaluation card → summary → history; no
  console errors.
- **Found a critical bug without any paid call:** pointed the Anthropic SDK at a closed local port and
  called the provider → `TypeError: Messages.create() got an unexpected keyword argument 'temperature'`
  (anthropic 2.9.0). Real Anthropic mode returns 502 on every request; tests did not cover it
  (`pragma: no cover`). OpenAI path reached the network layer (signature OK).
- Other findings: placeholder keys from `.env.example` reported as `llm_ready: true`; worst-case
  latency ~6 min (timeout × SDK retries × output retry); answer delimiter not escaped; `pytest`
  creates the dev DB via module-level `create_app()`; evaluation dataset, REFLECTION.md, more agent
  sessions and second-member commits missing.

## Task 2 — concept v2 plan (docs only)
Team approved a new concept (IT students, resume PDF, personalised + adaptive questions, voice,
training/simulation modes, progress chart, RU/EN, $0 budget, Groq).
- Groq docs read via a fetch sub-agent: models, structured outputs, speech-to-text, text-to-speech,
  data retention, OpenAI compatibility. **The rate-limits page could not be fetched**; free-plan
  limits were taken from third-party summaries and marked "unverified" in the docs.
- Key facts used: `openai/gpt-oss-120b` / `gpt-oss-20b` are production models with strict JSON
  schema; Llama 3.3 70B is Enterprise-only; Groq TTS has **no Russian** → browser speech synthesis;
  Whisper on Groq for STT.
- Wrote `docs/plan-history/PLAN_v1_2026-11-16.md` (verbatim copy), new `PLAN.md`,
  `docs/ARCHITECTURE.md`, `docs/API_CONTRACT.md`.

## Task 3 — plan corrections + Groq integration (this session's code change)
Corrections from the team: real Groq verified today; API contract agreed by both developers before
parallel work; evaluation starts early; never reset the existing DB automatically → PLAN.md v2.1,
ARCHITECTURE §5 (additive migration with backup), API_CONTRACT status line.

Implementation (resume, voice, adaptive questions and UI were explicitly out of scope):
- `config.py`: `GROQ_API_KEY`, `GROQ_MODEL` (default `openai/gpt-oss-120b`), optional
  `GROQ_RESPONSE_FORMAT`, `GROQ_REASONING_EFFORT`, `GROQ_MAX_COMPLETION_TOKENS`, `GROQ_BASE_URL`,
  `LLM_MAX_RETRIES`; `is_placeholder_key()`.
- `llm.py`: typed errors (`LLMBadOutputError`, `LLMRateLimitError`, `LLMTimeoutError`,
  `LLMConfigError`) with HTTP status + code + safe public message; `GroqProvider` on the existing
  `openai` SDK with strict JSON schemas; mapping of SDK errors (429 + `retry-after`, timeout, 401/403,
  404, 400 `json_validate_failed`, 413, 5xx, connection); truncated/empty output treated as bad output.
  Mock, OpenAI and Anthropic providers kept.
- `main.py`: one exception handler → `{"detail","code"}` (+ `retry_after_seconds`, `Retry-After`).
- Before writing tests, checked the installed SDK: `openai 3.51.0` uses `httpx2`; prototyped
  `httpx2.MockTransport` to confirm 429/timeout exceptions and accepted parameters.
- `tests/test_groq.py`: 34 tests running the **real OpenAI SDK against an in-memory transport**
  (request shape, RU questions, retries, every error class, no leak of upstream text, API mapping,
  nothing saved on failure, unconfigured health). `test_llm.py` now also checks `groq` without key.
- Docs: README (env vars, errors, Groq section), DECISIONS D7–D8, CLAUDE.md, `.env.example`,
  `requirements.txt` (pinned `httpx2` used by tests), `scripts/groq_live_check.py`.

Results:
- `python -m pytest -v` → **56 passed** on the first run (22 existing + 34 new); 57 after Task 4
  added one usage-tracking test → [pytest_backend.txt](2026-12-07_session-02_evidence/pytest_backend.txt)
- `python -m pytest eval -v` → **3 passed** → [pytest_eval.txt](2026-12-07_session-02_evidence/pytest_eval.txt)
- `scripts/groq_live_check.py` without a key → `NOT CONFIGURED`, exit 2 →
  [live_check_no_key.txt](2026-12-07_session-02_evidence/live_check_no_key.txt)
- Frontend code unchanged in this session (build last verified during the audit).

## Task 4 — live Groq verification (free plan, fictional data)
The operator put a key into the git-ignored `backend/.env`. The agent checked only that it was
present and shaped like a Groq key (never printed). Additions before the run: `GroqProvider` now
records per-call token usage and Groq `x-ratelimit-*` headers (`usage_log`), plus one unit test →
`pytest` **57 passed** ([pytest_backend.txt](2026-12-07_session-02_evidence/pytest_backend.txt)).

| check | result | evidence |
|---|---|---|
| `scripts/groq_live_check.py` — EN + RU: 6 questions each, strong vs weak answer grading | **13/13 checks PASS**; EN strong 5/5/5 vs weak 1/1/1; RU strong 4/4/5 vs weak 2/1/1; 6 calls, 6 323 tokens | [live_check.txt](2026-12-07_session-02_evidence/live_check.txt), [json](2026-12-07_session-02_evidence/live_check_result.json) |
| Full HTTP scenario (uvicorn on Groq, temporary DB): health → create EN/RU sessions → 2 answers each → finish → 409 after finish → re-read → history | all expected statuses; `provider=groq`, `is_mock=false`; 6 calls, 6 209 tokens; HTTP 1.1–2.3 s | [api_scenario.txt](2026-12-07_session-02_evidence/api_scenario.txt), [tokens](2026-12-07_session-02_evidence/api_scenario_server_tokens.txt) |
| Error paths on the real API: invalid key, unknown model, 0.05 s timeout, `json_object` mode, reasoning effort omitted | 401 → 503 `AI_NOT_CONFIGURED`; 404 → 503; timeout → 504 `AI_TIMEOUT`; both alternative modes return valid output | [live_error_checks.txt](2026-12-07_session-02_evidence/live_error_checks.txt) |
| Same answer graded 3× | identical scores 3/1/1, wording of `top_fix` varies | [live_stability.txt](2026-12-07_session-02_evidence/live_stability.txt) |

Verified limits from response headers: 1 000 requests/day, 8 000 tokens/minute
(gpt-oss-120b). After 6 quick calls only 2 597 tokens of the minute window were left.

Problems found in live output (recorded in ARCHITECTURE §8 and PLAN risks, not fixed in this session):
1. Question sets repeat between runs (temperature ≈ 0, same prompt).
2. `improved_answer` sometimes invents facts despite the placeholder rule.
3. `improved_answer` contains Markdown (`**Situation:**`), shown raw in the UI.
4. A correct but short technical answer gets Structure 1 (STAR strictness on technical questions).
5. RU motivation question mentions "в нашей компании" without a company context.
6. Fast batches hit the 8 000 TPM window quickly → the evaluation runner must pace on headers.
Note on the scenario itself: the RU "strong" answer was written in advance and did not match the
generated question, so the model correctly scored it relevance 1 — evidence that relevance is
checked, not a defect.

Total live usage today: 20 requests (3 of them rejected before generation), ≈ 19k tokens.

## Problems encountered
| problem | handling |
|---|---|
| Project folder empty | cloned the public repo; later cloned into `AI-coach` for the docs/code work |
| Vite bound to IPv6 only on Windows | used `localhost` instead of `127.0.0.1` |
| Anthropic provider broken by SDK signature | found offline; documented; Groq tests now exercise the real SDK |
| Groq rate-limits page not fetchable | used third-party figures, marked unverified; later confirmed RPD/TPM from live response headers |
| Live API scenario must not touch the developer DB | ran uvicorn with `DATABASE_URL` pointing to a temporary file |
| C: drive nearly full (~12 GB free) | reused one virtualenv outside OneDrive; no `node_modules` in the project folder |
