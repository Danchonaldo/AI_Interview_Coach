# Agent session 07 — 2026-12-10 — AI fixes, Evaluation v2, final checks and docs

- **Tool:** Claude Code (Claude desktop app, Code tab), model Claude Opus 5.5
- **Operator:** project team (repository owner's machine, Windows 11)
- **Date:** 2026-12-10 (from ~04:20 UTC+5), same conversation and working copy as sessions 02–06,
  local branch `docs/plan-v2` on top of commit `6fcd3ea`. **Nothing was committed or pushed.**

## How this log was produced (read first)
Written by the agent from its own tool history. Run data: `eval/runs/` (git-ignored) and curated
copies in `eval/results/v2-groq/`. The agent did not fill or change any rating form.
"Agent review" means the agent's own reading, not human evaluation.

## Task (prompt summary)
Bring the project to final readiness for the Dec 13 code freeze, autonomously, in eight stages:
audit; AI improvements (technical answers without mandatory STAR, factual correctness, Intern/
Junior level, less repetition, grounded recommendations, regression tests); Evaluation v2 (re-grade
the original set, a separate 20-answer hold-out set, honest labelling, free-tier limits, resumable
runs, human-rating materials); full product check; engineering quality; documentation (incl. a
REFLECTION draft from real sessions); defense materials; final criteria audit. Budget $0, keep the
design, no commit/push/merge/deploy/tag without permission, never fabricate.

## What was done
1. **Audit.** Criteria taken from the course requirements quoted in the session-01 task prompt
   and PLAN §5/§13. Main gaps: v2 work uncommitted (one author per commit), REFLECTION missing,
   evaluation fixes pending, docs in "design" state.
2. **v1 snapshot.** Before editing, `backend/app` and `eval/*.py` were copied to the scratchpad;
   its prompt fingerprint reproduced v1 (`e338e49b1f252e1f`), so v1 prompts could be re-run on new data.
3. **AI changes** (DECISIONS D15): rubric v2, `category` passed to the grader, category-specific
   improved-answer rules, number grounding that keeps knowledge numbers for technical answers,
   level rules / no coding tasks / random behavioral themes / recent-question exclusion for
   question generation, `weak_criteria` + grounding rules + id filter for recommendations, Russian
   STAR step lists translated. 18 regression tests (`backend/tests/test_ai_v2.py`); test doubles
   updated to accept the new keyword arguments (no assertion changed).
4. **Evaluation v2.** Plan written before any v2 call (`eval/RUN_PLAN_v2.md`); hold-out set of 20
   new answers (`eval/data/holdout_v2.jsonl`, sha256 `8379a844…`), blank human forms
   `eval/forms/holdout_v2/`. Runs from a frozen v2 code snapshot (fingerprint `e3a38f88bab4cf74`):
   questions → grade 60 → hold-out (v2) → recommendations → hold-out (v1 snapshot) → stability.
   New `eval/compare_versions.py`; `analyze.py` gained a by-category table with bias.
5. **Product checks** (clean copy of the repository files in the scratchpad, fresh venv and `npm ci`):
   UI smoke (Playwright) passed twice; resume/anonymisation and training/simulation API checks all
   PASS on mock; sessions for all 5 professions × 2 languages × 2 levels; error paths (invalid key →
   503 `AI_NOT_CONFIGURED`, 422, 404); desktop 1366 px and mobile 375 px screenshots without
   horizontal overflow, including History/chart/XP on a copy of a DB with real Groq sessions.
6. **Fixes from the checks:** results list on mobile squeezed a follow-up's question text to
   "C…" (tags now wrap); answer placeholder suggested STAR for technical questions (now per category).
7. **Docs:** README, PLAN §5a, CLAUDE.md, DECISIONS D15, REFLECTION draft, agent-logs index,
   docs/DEFENSE.md, docs/FINAL_AUDIT.md, eval reports.

## Problems encountered (real)
- **Groq daily token quota is a refilling bucket**, not a midnight reset: the request counter showed
  `x-ratelimit-reset-requests: 1h20m38.4s` with 944 of 1000 left (≈ 86 s per request), and after
  ~97K tokens the API answered 429 with "retry after ~762 s" for a ~1.8K-token call (≈ 2.4 tokens/s
  ≈ 200K/day). So the v2 runs proceed at ~4–5 graded answers per hour; the chain script waits
  15 minutes on every stop and resumes. The order was changed mid-run (stability last).
- My first versions of a STAR-word translation broke a protected behaviour ("Result rate" must stay
  English) — caught by an existing test; narrowed to lists of two or more step names.
- Shell-heredoc Python wrote `\b` as a backspace character into regexes of `compare_versions.py`;
  found because the calibration on v1 data returned 0 hits; rewritten and checked for `\x08`.
- One backend test run showed `1 failed, 165 passed` right after an edit; 11 later runs (8 in a
  loop) were all green; the failing test name was not captured.
- `backend/data/interview_coach.db` (the real local DB) turned out to contain no sessions; History,
  XP and chart were checked on a copy of a scratch DB with 6 finished real-Groq sessions from session 05.

## Checks executed
- `pytest` backend: 166 passed (repo venv and clean venv). `pytest eval`: 18 passed.
- `npm ci && npm run build` in the clean copy: OK. `npm audit`: 0 vulnerabilities.
  `pip-audit -r requirements.txt`: no known vulnerabilities.
- Publishable files (`git ls-files -co --exclude-standard`, 217 files): no keys, no `.env`, no DBs,
  logs or build output; only `@example.com` e-mails; xlsx forms carry no author metadata.
  `git log -p` has no key patterns.

## Not verified / open
- Live Groq run of the full product journey with the v2 prompts (the eval exercised the same
  provider code paths; the engine wiring is covered by tests on fakes).
- Real microphone and real voices; Safari.
- Human rating of the hold-out set; second human rater; human quality ratings.
- Results of runs still in progress at the time of writing are reported in
  `eval/results/v2-groq/REPORT.md` with their status.

## Part 2 — local commit (same day, second request)
Task: commit the finished work locally (no push/merge/tag), without stopping the Evaluation v2
chain and without its unfinished results; remove Marketing Intern from new interviews while keeping
old sessions working (agreed earlier by the team); explain the five "failed" background tasks;
check diff, tests and secrets.
- **Five "failed" background tasks:** all five were stopped by the agent with TaskStop (status
  `killed`): the first eval chain (stopped on purpose to reorder the remaining runs; it resumed as a
  new chain from the same run files) and four dev servers (mock backend :8000, Vite :5173, backend
  on a DB copy :8001, Vite :5174) stopped at clean-up. Their logs contain no errors (the 422/404
  lines are the agent's deliberate error-path checks). None was a real failure.
- **Marketing Intern (DECISIONS D16):** `schemas.NEW_SESSION_ROLES` (4 IT professions) drives
  `/meta` and the `POST /sessions` validation; labels and mock questions for `marketing_intern` stay
  for old sessions. `test_meta_progress.py`: the expected profession list was updated to the new
  decision and the "every profession has mock questions" loop now iterates the offered professions
  (the BANK/labels check still covers the legacy role); two new tests (422 for new sessions; an old
  session is readable, answerable, finishable, labelled). Backend 168 passed, eval 18 passed.
- **Not committed:** `eval/results/v2-groq/` (the run is still in progress) and the git-ignored
  raw runs in `eval/runs/`.

## Part 3 — evaluation optimisation, stop, release (2026-12-10 … 2026-12-13)
- Dec 10: the remaining v2 runs were re-ordered (v1/v2 comparison and hold-out first) and stability
  was reduced to 10 × 2 — documented in `eval/RUN_PLAN_v2.md` before any repeat result. Waiting on
  429 changed from a fixed 15 min to the provider's retry-after + 30 s.
- Dec 10 ~01:01 UTC: on the owner's request the chain was stopped between calls (no request in
  flight). State: v2 grades 54/60, questions 8/8; hold-out, recommendations, stability not started.
  Frozen code copies and a resume script were copied to the git-ignored `eval/runs/_resume/`;
  a dry run confirmed 64 remaining calls and no repeats; snapshot fingerprints match the manifests.
  Two leftover Vite servers from the agent's own clean-copy checks were found and stopped.
- Dec 13 (code freeze): no new Groq calls. Published the actual partial v2 results: v1 and v2 on
  the same 54 answers 0.833 → 0.907 within ±1 (technical 0.65 → 0.94; situational 0.93 → 0.79,
  a regression: 2 situational answers graded stricter than the human), written up as a dev-set
  result, not an independent check. README, REFLECTION (statuses only; personal sections left
  empty), FINAL_AUDIT, DEFENSE updated; final tests, build and secret scan; release commit and tag
  `v1.0` with the owner's permission.

