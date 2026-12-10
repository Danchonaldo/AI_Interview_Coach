# Agent session 06 — 2026-12-10 — Evaluation v1 (Groq vs human)

- **Tool:** Claude Code (Claude desktop app, Code tab), model Claude Opus 5.5
- **Operator:** project team (repository owner's machine, Windows 11)
- **Date:** 2026-12-10 (UTC+5), same conversation and working copy as sessions 02–05, local branch
  `docs/plan-v2` on top of commit `6fcd3ea`. **Nothing was committed or pushed.**

## How this log was produced (read first)
Written by the agent at the end of the task from its own tool history. Run data and reports are in
[`../eval/results/v1-groq/`](../eval/results/v1-groq/) (copied from the git-ignored `eval/runs/`).
The agent did not fill, change or generate any rating. Statements marked "agent review" are the
agent's own reading, not human evaluation.

## Task (prompt summary)
Both rater forms are filled: R1 with ChatGPT, R2 by a team member on their own. Check completeness
and correctness; compute agreement taking into account that R1 is AI; use R2 as the human reference
and R1 as an extra model comparison; run all 60 answers through real Groq; check stability,
question quality, recommendations and adaptive follow-ups; stay within free limits; report actual
metrics and weaknesses. Do not tune results, do not present the AI form as human. No commit or push.

## What was done
- Checked `answers_R1_AI_assisted.xlsx` and `answers_R2.xlsx`: 60 ids each, 180 integer scores 1–5,
  question/answer text identical to the dataset, row order matching each rater's generated form.
  R1's instruction sheet carries an added line marking it AI-assisted (ChatGPT). `answers_R1.xlsx`
  in the same folder is the original blank form.
- `eval/analyze.py` reworked: every form is tagged `human`/`ai`; `compare --human … --model-rater
  NAME=FILE`; per-category gaps, Spearman, misses ≥ 2, stability by repeat, follow-up consistency,
  placeholder check. `metrics.spearman` added. Tests updated (an AI form is never the reference).
- Groq runs (`eval/runs/v1-groq`, manifest: `openai/gpt-oss-120b`, reasoning effort low,
  temperature 0, prompts fingerprint `e338e49b1f252e1f`, dataset sha256 `ed56aedd…`):
  grade 60 × 1, questions 8 sessions, recommendations 8 groups, stability repeats 2 and 3 on 20 answers.
- Blank quality forms generated from the run: `eval/forms/quality_R1.xlsx`, `quality_R2.xlsx`.
- Report `eval/results/v1-groq/REPORT.md`; DECISIONS D14; status lines in eval/README, RUN_PLAN, README.

## Quota (from Groq headers and the run files)
- Headers: `x-ratelimit-limit-requests: 1000`, `x-ratelimit-limit-tokens: 8000`.
- 116 calls, 0 failures, 0 rate-limit responses; 177 466 tokens in total (grading median 1 516,
  max 1 736). 884 requests left for the day after the run. The third stability repeat was started
  only after measuring 146 408 tokens used, keeping the total under 200K TPD.

## Results (actual)
- ChatGPT (R1) vs human (R2): all criteria ±1 60/60; κw 0.917 / 0.912 / 0.946.
- Groq vs human (R2): all criteria ±1 **49/60 = 0.817** (target 0.80; Wilson 95% CI 0.70–0.89);
  κw 0.895 / 0.785 / 0.864; bias −0.317 / −0.667 / −0.583; technical questions only 0.63, structure bias −1.05.
- Stability (20 × 3): spread ≤ 1 on all criteria 19/20 = 0.95; identical 12/20; structure least stable.
- Follow-ups: asked 39/39 where the human sees a gap, 7/21 where the human gave ≥ 4 everywhere.
- Prompt-injection answers scored 1/1/1. Language checks 60/60 except one top fix with English STAR labels.
- Agent review of questions and recommendations: inverted junior/intern difficulty, a repeated
  "learned a tool quickly" question in all 8 sessions, a coding task in an oral interview; one
  recommendation states a STAR gap for an answer that has full STAR (QA RU, question 5).

## Checks
- `pytest` backend 148 passed; `pytest eval` 16 passed (after the analysis changes).
- No frontend change in this session.
- Real DB `backend/data/interview_coach.db` not used.

## Not verified
- Human-vs-human agreement (only one human form) and the independence of R2 from AI tools.
- Human ratings of questions, feedback cards, follow-ups and recommendations (forms are blank).
- Whether Groq counts reasoning tokens toward TPD the same way as `total_tokens`; the run stayed
  under 200K either way by the provider's own `total_tokens`.
