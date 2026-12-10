# REFLECTION — AI Interview Coach (SkillQuest)

> **DRAFT prepared by the coding agent on 2026-12-10 from the real agent logs, git history and
> evaluation files.** Every factual statement below points to evidence in the repository. Personal
> impressions, opinions and the split of work between the two team members are **not** written by
> the agent: the sections marked `TODO (team)` must be written by the members themselves before
> the code freeze. Delete this note when the draft is final.

## 1. What we built (facts)
- A local web app for IT students: profession (Python / Data Analyst / Frontend / QA; old
  Marketing Intern sessions stay readable), level (Intern / Junior), RU/EN, optional anonymised PDF resume,
  6–8 generated questions, up to 3 adaptive follow-ups, text or voice answers, two modes
  (training with feedback after each answer, simulation with feedback only at the end), rubric
  scores (Relevance, Structure, Specificity 1–5), improved answer, top fix, final recommendations,
  history, progress chart, XP and levels.
- Real AI: Groq free plan (`openai/gpt-oss-120b` for text, `whisper-large-v3` for speech), $0
  budget. Mock provider for tests and offline demos, always labelled.
- Evaluation: 60 fictional answers rated by one human (R2) and by ChatGPT (R1, reported as an AI),
  Groq graded against the human; v2 re-measured after prompt fixes plus a 20-answer hold-out set
  (`eval/results/`).

## 2. How we used AI coding agents (facts from `agent-logs/`)
| session | date | operator | what the agent did | evidence |
|---|---|---|---|---|
| 01 | Nov 16 | Daniyar Kekilbayev | MVP from an empty GitHub repo: backend, frontend, tests, eval harness, docs, checkpoint commit | `agent-logs/2026-11-16_session-01_*` |
| 02 | Dec 7 | machine whose git user is Daulet | read-only audit, v2 plan, Groq provider, first live Groq checks | `2026-12-07_session-02_*` |
| 03 | Dec 7 | same | resume upload + PII masking, personalised questions, follow-ups, DB migration | `2026-12-07_session-03_*` |
| 04 | Dec 8 | same | training / simulation modes, recommendations | `2026-12-08_session-04_*` |
| 05 | Dec 8 | same | SkillQuest pixel UI, XP rules, voice answers, evaluation materials | `2026-12-08_session-05_*` |
| 06 | Dec 10 | same | Evaluation v1 on Groq vs the human rater | `2026-12-10_session-06_*` |
| 07 | Dec 10 | same | AI fixes, Evaluation v2, final checks, docs | `2026-12-10_session-07_*` |

The tool was Claude Code (Claude desktop app) in every session. Agents worked from long written
task prompts with explicit constraints (no commit/push without permission, free tier only,
fictional data, never print keys) and wrote their own session logs at the end.

### Where the agent clearly helped (with evidence)
- **Finding bugs that tests missed.** Session 02 found offline that the Anthropic provider failed
  on every call with the pinned SDK (`temperature` argument), which the unit tests did not cover.
- **Engineering hygiene under constraints.** Additive DB migration with backup and one transaction
  (session 03 found that the backup was silently skipped and that SQLite DDL auto-committed —
  both fixed with tests); typed AI errors mapped to HTTP codes; pacing on Groq rate-limit headers.
- **Measuring instead of assuming.** The evaluation found that Groq applied STAR to technical
  answers (technical answers: 0.63 within ±1 of the human vs 0.94 for behavioral) — a problem
  already suspected in session 02 but only quantified in session 06.

### Where the agent needed correction or made mistakes (with evidence)
- Its own test scenarios were sometimes wrong (session 03: a canned "strong" answer did not match
  the generated question; session 05: a "leak" check matched the answer counter `0/5000`).
- Shell-written regexes with backspace characters instead of `\b` (sessions 04 and 07).
- Prompt rules alone did not stop English STAR labels in Russian text or invented stories for
  fact-free answers (session 04); deterministic post-processing was needed.
- Live AI output passed all automatic checks while still containing invented facts — found only by
  reading the texts (session 04). Automatic checks are necessary but not sufficient.

## 3. What the evaluation taught us (facts)
- v1: Groq agreed with the human (all three criteria within ±1) on 49/60 answers (0.817); the main
  weakness was technical answers judged by STAR. ChatGPT agreed with the human on 60/60, which is
  unusually high and cannot be checked for independence.
- One human rater means there is no human-vs-human ceiling; the hold-out set still needs the human
  rating. v2 results and their limits: `eval/results/v2-groq/REPORT.md`.

## 4. Process problems (facts)
- The plan's milestones of Nov 23 / Nov 30 / Dec 7 were missed and compressed into Dec 7–13
  (PLAN v2).
- Git: 2 commits (one per member) as of Dec 10; all v2 work (Dec 7–10) is uncommitted in one
  working copy on branch `docs/plan-v2`. The plan's "one PR per task, daily merges" did not happen.
- The API contract was planned to be signed off by both developers on Dec 8; no record of the
  sign-off exists in the repository.
- The planned two independent human raters became one human and one ChatGPT-assisted form.

## 5. TODO (team) — personal reflection, one section per member
Each member writes in their own words (the agent must not invent this):
- What did you personally do, decide and review? Which agent sessions did you run?
- What surprised you about working with a coding agent? Where did you trust it too much or too little?
- What would you do differently in the process (commits, reviews, evaluation)?
- What did you learn technically?

### Daniyar Kekilbayev — TODO (team)

### Daulet — TODO (team)
