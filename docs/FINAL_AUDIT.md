# Final audit against the course criteria — 2026-12-13 (code freeze, v1.0)

Criteria as given in the course brief (quoted in `agent-logs/2026-11-16_session-01_task-prompt.md`)
and in PLAN §5/§13. Status: **done** · **partial** · **open (team)** — work only the team can do.
Every "done" points to something that was executed or exists in the repository.

| # | criterion | status | evidence |
|---|---|---|---|
| 1 | Working product, full user journey | **done** | UI smoke (Playwright) passed in a clean environment: training, simulation, voice answer, history, XP (`scripts/ui_smoke.py`); resume → personalised questions → follow-ups → no PII: `scripts/personal_interview_check.py` all PASS (EN, RU); modes: `scripts/modes_check.py` all PASS; all professions × EN/RU × Intern/Junior created sessions (201) on Dec 10; since D16 only the 4 IT professions are offered and `marketing_intern` gets 422 (tested); real Groq journeys recorded in sessions 02–05 |
| 2 | Meaningful AI feature (not a wrapper) | **done** | rubric grading with strict JSON + validation + one retry, adaptive follow-up rule, resume-grounded questions, grounded recommendations, speech recognition; `backend/app/llm.py`, `interview_engine.py`, `stt.py`; DECISIONS D8–D15 |
| 3 | Real AI provider, no silent mock fallback | **done** | Groq free plan; typed errors → 429/502/503/504; mock always labelled (`is_mock`, UI badge); tests `test_groq.py`, `test_api.py` |
| 4 | Evaluation: dataset, human reference, metrics, reproducible run | **done (v1) / partial (v2)** | 60 answers, human R2, AI R1 kept separate, `eval/results/v1-groq/REPORT.md` (0.817 within ±1, stability 0.95). v2 (`eval/results/v2-groq/REPORT.md`): 54/60 re-graded — 0.907 vs 0.833 for v1 on the same 54, technical 0.65 → 0.94, situational 0.93 → 0.79; questions 8/8 done; hold-out, v2 recommendations and v2 stability **not run** (free-plan quota vs deadline); plan and its documented change: `eval/RUN_PLAN_v2.md` |
| 4a | Evaluation independence (no tuning on the test set) | **not met for v2** | hold-out set written before any v2 result (sha256 in RUN_PLAN_v2) but **not graded** (neither AI nor human); v2 numbers are on the dev set the fixes came from and are reported as such |
| 4b | Two human raters | **open (team)** | one human (R2); R1 filled with ChatGPT (D14). A second human form can still be filled: `eval/forms/answers_R1.xlsx` |
| 4c | Human review of questions / cards / recommendations | **open (team)** | forms ready for v1: `eval/forms/quality_R1.xlsx`, `quality_R2.xlsx` (not filled) |
| 5 | Tests | **done** | Dec 13, before the release commit: backend `pytest` 168 passed; `pytest eval` 18 passed; `npm run build` OK (clean copy with `npm ci`); UI smoke passed on Dec 10 |
| 6 | README with setup and run instructions | **done** | `README.md` (quick start, Groq setup, tests, evaluation, limitations) |
| 7 | PLAN.md | **done** | `PLAN.md` incl. §5a status and deviations |
| 8 | DECISIONS.md | **done** | D1–D16 |
| 9 | CLAUDE.md / AGENTS.md | **done** | `CLAUDE.md` (single source), `AGENTS.md` points to it |
| 10 | 3–5 genuine agent logs | **done** | 7 logs, 5 marked as key in `agent-logs/README.md` |
| 11 | REFLECTION.md | **partial** | factual part complete (`REFLECTION.md`); **personal sections of both members are empty** at the code freeze — not written by the agent |
| 12 | Meaningful commits from every member | **partial** | `git log`: Daniyar Kekilbayev — 97ef341 (Nov 16 MVP); Daulet — 6fcd3ea, bb674fc and the release commit (Dec 8–13). Each member has a commit, but the history is a few large commits, not per-task PRs |
| 13 | No secrets / personal data in the repository | **done** | publishable files re-scanned on Dec 13 before the release commit: no keys, no `.env`, no DB/log/build files, only `@example.com` e-mails, xlsx without author metadata; `git log -p` clean; `.gitignore` covers `.env`, `backend/data/`, `eval/runs/` |
| 14 | Dependencies and security | **done** | `npm audit`: 0 vulnerabilities; `pip-audit`: no known vulnerabilities; no new runtime dependency after Dec 8 |
| 15 | Clean-environment start | **done** | fresh copy, new venv, `pip install -r requirements.txt`, `npm ci`, tests + build + smoke passed |
| 16 | Desktop and mobile layout | **done** | 1366 px and 375 px screenshots of every screen, 0 px horizontal overflow; two mobile fixes on Dec 10 |
| 17 | Error handling (API, limits) | **done** | 503/422/404/409 exercised live on mock; 429 with `Retry-After` and timeouts covered by unit tests; eval runner stops and resumes on 429 (happened for real on Dec 10) |
| 18 | Submission = link to a commit | **done** | branch `docs/plan-v2` and tag `v1.0` on GitHub (`Danchonaldo/AI_Interview_Coach`); the default branch is still `checkpoint/2026-11-16` (no merge was made) |
| 19 | Defense materials | **done (draft)** | `docs/DEFENSE.md` (demo, video, agent talk, architecture, evaluation, Q&A, speaker split to confirm) |

## Deviations from the approved plan (not hidden)
- UI labels English only (PLAN §3.9 planned RU labels too); questions/feedback follow the language.
- No per-task PRs / daily merges; the API contract sign-off is not recorded.
- Not verified: real microphone/voices on a physical device in this session (session 05 did real
  Whisper calls), Safari, a live Groq run of the full product with the v2 prompts.
