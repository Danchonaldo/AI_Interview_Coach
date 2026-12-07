# Agent session 04 — 2026-12-08 — Training and simulation modes

- **Tool:** Claude Code (Claude desktop app, Code tab), model Claude Opus 5.5
- **Operator:** project team (repository owner's machine, Windows 11)
- **Date:** 2026-12-07 late evening → 2026-12-08 after midnight (UTC+5); same conversation and
  working copy as sessions 02–03, local branch `docs/plan-v2`. **Nothing was committed or pushed.**

## How this log was produced (read first)
Written by the agent at the end of the task from its own tool history. Outputs are quoted from what
the tools returned; saved outputs are in [`2026-12-08_session-04_evidence/`](2026-12-08_session-04_evidence/).
The raw transcript stays on the operator's machine (local paths, account details).

## Task (prompt summary)
Implement two modes per the API contract. Training: evaluation and recommendations after each answer,
retry, improved example without invented facts. Simulation: questions and adaptive follow-ups without
hints; scores and recommendations unavailable until finish, also via direct API requests; detailed
final report. Also: re-check the personalised interview in Russian, check follow-up limits, use only
fictional/anonymised CVs, keep existing sessions compatible, add tests, save the real agent session.
No design changes, no voice or charts, no commit/push. Technical report.

## What was done
- `models.py` / `db.py`: `interviewsession.mode` (`VARCHAR NOT NULL DEFAULT 'training'`) added to the
  additive migration list (backup first, one transaction).
- `interview_engine.py`: `evaluations_hidden(session)` — one rule for all serialisers; simulation
  re-answer → 409 `REANSWER_NOT_ALLOWED` before any LLM call.
- `main.py` / `schemas.py`: `mode` in `POST /sessions`; `evaluation: null` and `summary: null` while a
  simulation runs (answer response, `GET /sessions/{id}`, `GET /sessions`); `Session.mode`,
  `evaluations_hidden`; list item `mode`, `is_mock`, `used_resume`; `finish` adds recommendations and
  never fails because of them.
- `llm.py`: `recommend()` capability (`RecommendationSet`, strict Groq schema, mock version,
  `session_digest` with contact masking and 400-char answers, unknown question ids dropped);
  grading-prompt rule for fact-free answers (fill-in STAR outline, no story, one language);
  `localize_star_labels` for Russian.
- Frontend: logic-only null guards in `App.jsx` (`evaluation` may be null); no visual change, the UI
  still creates training sessions.
- `scripts/modes_check.py`: live check of both modes through the HTTP API (RU, fictional CV).
- Docs: API_CONTRACT (status, simulation rule, additive `evaluations_hidden`), ARCHITECTURE §4,
  README, DECISIONS D10, CLAUDE.md.

## Problems found and fixed (real)
1. **Invented stories for fact-free answers (live, Groq).** With "Не помню точно…" the improved
   answer was a complete fictional story (e.g. caching proposed to a client, a price A/B test that
   was "rolled back"), only the numbers were placeholders. All automated checks still passed — found
   by reading the texts. Fix: prompt rule for a fill-in outline. Re-check on the same 4 RU cases:
   outlines with bracketed prompts, no stories (`live_groq_weak_answer_recheck.json`).
2. **English STAR labels in Russian text** ("Situation:", "(Action)", "despite limited data").
   The prompt rule alone did not fix it (2 of 3 outlines in the re-check still had English labels),
   so labels are now replaced deterministically for `ru`. The saved re-check JSON shows the raw model
   output from before this code fix.
3. My shell-written regex contained backspace characters instead of `\b` (test failed); rewritten
   with explicit look-arounds; file checked for stray control characters.
4. A migration test row count changed because I added v1 fixture rows — test updated.

## Verification (executed)
- `pytest` backend: **115 passed** (was 100; new `test_modes.py`, extended `test_migration.py`,
  `test_personalization.py`). `pytest eval`: 3 passed. `npm run build`: OK.
- Leak test walks every GET route during a simulation and fails on any evaluation field.
- Live mock (`modes_check.py`): **27/27**.
- Live Groq (`modes_check.py`, RU): **29/29**. Simulation with the fictional RU CV: 6 questions,
  4 from the resume, none mention "нашей компании"; weak answers to Q1–Q3 → 3 follow-ups, weak answer to
  Q4 → none (limit reached); no evaluation data in any response; re-answer → 409; finish revealed
  9 evaluations and 3 recommendations in Russian with valid question ids. Training: evaluation after
  the answer, retry 201 with higher score (1/1/1 → 2/3/4), no second follow-up, recommendations.
- Tokens (from the server log): modes run **16 calls, 22 249 tokens** (15 602 prompt + 6 647
  completion; 8× HTTP 429 absorbed by the SDK retry, +7–12 s each); weak-answer re-check **4 calls,
  5 846 tokens**. Total this task: **20 calls, 28 095 tokens**, free plan, fictional data only.
- `backend/data/interview_coach.db` was not modified (LastWriteTime still 2026-12-07 23:42). It will get
  the `mode` column (with a backup) the next time the real server starts.
- Evidence scanned for key prefixes, local paths and account names: none found.

## Not done / open
- UI: mode switch, hiding the evaluation area and forward-only navigation in simulation,
  recommendations on the summary screen (design step).
- Not re-run end to end after fixes 1–2 (the re-check called the grader directly, 4 cases); the
  outline rule should be measured on the eval dataset.
- `/meta`, four IT professions, voice, progress chart.
