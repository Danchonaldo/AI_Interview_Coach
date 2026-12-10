# Final audit against the course criteria — 2026-12-10

Criteria as given in the course brief (quoted in `agent-logs/2026-11-16_session-01_task-prompt.md`)
and in PLAN §5/§13. Status: **done** · **partial** · **open (team)** — work only the team can do.
Every "done" points to something that was executed or exists in the repository.

| # | criterion | status | evidence |
|---|---|---|---|
| 1 | Working product, full user journey | **done** | UI smoke (Playwright) passed in a clean environment: training, simulation, voice answer, history, XP (`scripts/ui_smoke.py`); resume → personalised questions → follow-ups → no PII: `scripts/personal_interview_check.py` all PASS (EN, RU); modes: `scripts/modes_check.py` all PASS; all professions × EN/RU × Intern/Junior created sessions (201) on Dec 10; since D16 only the 4 IT professions are offered and `marketing_intern` gets 422 (tested); real Groq journeys recorded in sessions 02–05 |
| 2 | Meaningful AI feature (not a wrapper) | **done** | rubric grading with strict JSON + validation + one retry, adaptive follow-up rule, resume-grounded questions, grounded recommendations, speech recognition; `backend/app/llm.py`, `interview_engine.py`, `stt.py`; DECISIONS D8–D15 |
| 3 | Real AI provider, no silent mock fallback | **done** | Groq free plan; typed errors → 429/502/503/504; mock always labelled (`is_mock`, UI badge); tests `test_groq.py`, `test_api.py` |
| 4 | Evaluation: dataset, human reference, metrics, reproducible run | **done (v1) / partial (v2)** | 60 answers, human R2, AI R1 kept separate, `eval/results/v1-groq/REPORT.md` (0.817 within ±1, stability 0.95); v2 re-grade + 20-answer hold-out: `eval/results/v2-groq/REPORT.md`; plan fixed before the run `eval/RUN_PLAN_v2.md` |
| 4a | Evaluation independence (no tuning on the test set) | **partial** | hold-out set written before any v2 result (sha256 in RUN_PLAN_v2); **human rating of the hold-out is missing** → only AI-vs-AI on hold-out |
| 4b | Two human raters | **open (team)** | one human (R2); R1 filled with ChatGPT (D14). A second human form can still be filled: `eval/forms/answers_R1.xlsx` |
| 4c | Human review of questions / cards / recommendations | **open (team)** | forms ready: `eval/forms/` (quality forms for v1; v2 forms generated after the run) |
| 5 | Tests | **done** | backend `pytest`: 168 passed; `pytest eval`: 18 passed; `npm run build` OK; same results in a fresh venv + `npm ci` |
| 6 | README with setup and run instructions | **done** | `README.md` (quick start, Groq setup, tests, evaluation, limitations) |
| 7 | PLAN.md | **done** | `PLAN.md` incl. §5a status and deviations |
| 8 | DECISIONS.md | **done** | D1–D16 |
| 9 | CLAUDE.md / AGENTS.md | **done** | `CLAUDE.md` (single source), `AGENTS.md` points to it |
| 10 | 3–5 genuine agent logs | **done** | 7 logs, 5 marked as key in `agent-logs/README.md` |
| 11 | REFLECTION.md | **partial** | factual draft `REFLECTION.md`; **personal sections must be written by each member** |
| 12 | Meaningful commits from every member | **open (team)** | `git log`: 2 commits (Daniyar Kekilbayev 97ef341, Daulet 6fcd3ea); **all v2 work since Dec 8 is uncommitted** on `docs/plan-v2` |
| 13 | No secrets / personal data in the repository | **done** | 217 publishable files scanned: no keys, no `.env`, no DB/log/build files, only `@example.com` e-mails, xlsx without author metadata; `git log -p` clean; `.gitignore` covers `.env`, `backend/data/`, `eval/runs/` |
| 14 | Dependencies and security | **done** | `npm audit`: 0 vulnerabilities; `pip-audit`: no known vulnerabilities; no new runtime dependency after Dec 8 |
| 15 | Clean-environment start | **done** | fresh copy, new venv, `pip install -r requirements.txt`, `npm ci`, tests + build + smoke passed |
| 16 | Desktop and mobile layout | **done** | 1366 px and 375 px screenshots of every screen, 0 px horizontal overflow; two mobile fixes on Dec 10 |
| 17 | Error handling (API, limits) | **done** | 503/422/404/409 exercised live on mock; 429 with `Retry-After` and timeouts covered by unit tests; eval runner stops and resumes on 429 (happened for real on Dec 10) |
| 18 | Submission = link to a commit | **open (team)** | needs commit + push with the team's permission |
| 19 | Defense materials | **done (draft)** | `docs/DEFENSE.md` (demo, video, agent talk, architecture, evaluation, Q&A, speaker split to confirm) |

## Deviations from the approved plan (not hidden)
- UI labels English only (PLAN §3.9 planned RU labels too); questions/feedback follow the language.
- No per-task PRs / daily merges; the API contract sign-off is not recorded.
- Not verified: real microphone/voices on a physical device in this session (session 05 did real
  Whisper calls), Safari, a live Groq run of the full product with the v2 prompts.
