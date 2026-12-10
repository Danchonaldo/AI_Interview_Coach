# AI evaluation framework

Status on 2026-12-10: **v1 run done** with Groq `openai/gpt-oss-120b` against ONE human rater (R2);
a second form filled with ChatGPT (R1) is reported as another AI grader, never as a human reference.
Results and weaknesses: [results/v1-groq/REPORT.md](results/v1-groq/REPORT.md) (Russian). Human
ratings of questions, feedback cards, follow-ups and recommendations are still pending
(`forms/quality_R*.xlsx`). The run plan, free-tier budget and anti-tuning rules are in
[RUN_PLAN.md](RUN_PLAN.md).

## What is evaluated

1. **Human agreement** — do two team members rating independently agree? (the ceiling for the AI)
2. **Grader agreement** — do Groq rubric scores match the human consensus?
3. **Grader stability** — does the same answer get the same scores on repeated runs?
4. **Question relevance** — are generated questions job-relevant, level-appropriate and clear?
5. **Recommendation quality** — per-answer feedback cards and end-of-interview recommendations.
6. **Adaptive follow-ups** — when the product would ask one, and whether it targets the real gap.

## Rubric

The single source of truth is [`backend/app/rubric.py`](../backend/app/rubric.py). It is inserted
verbatim into the grader prompt and into the rater forms. Three criteria, integer 1–5 each:
**Relevance**, **Structure**, **Specificity**. Rubric v1 (used by the human rater and by the v1 run)
applied STAR to every answer; rubric v2 (Dec 10, `RUBRIC_VERSION`) keeps STAR for
behavioral/situational questions, judges technical answers by logical flow and caps a factually
wrong explanation at RELEVANCE 3 (DECISIONS D15). The v1 human labels were therefore made under
v1 wording — see the v2 report for what this means for the comparison.

## Files

| file | what |
|---|---|
| `data/answers_v1.jsonl` | 60 fictional answers: Python Developer, Data Analyst, Frontend Developer, QA Engineer × 15; 30 EN / 30 RU; 5 weak / 5 medium / 5 strong per role by design, incl. edge cases. **No ratings.** |
| `data/subsets_v1.json` | pre-registered subsets (stability 20, feedback cards 24, question sessions 8), seeded |
| `forms/answers_R1.xlsx`, `forms/answers_R2.xlsx` | blank rater forms: instructions, rubric, 60 answers in a different order per rater, 1–5 drop-downs |
| `make_forms.py` | builds the answer forms, and the quality forms (questions, cards, follow-ups, recommendations) from a run |
| `run_eval.py` | the AI side: `grade`, `questions`, `recommend`; paced, budgeted, resumable, `--dry-run` |
| `analyze.py` | `raters` (inter-rater agreement, adjudication list, consensus), `compare` (AI vs humans, stability, follow-ups), `quality` |
| `metrics.py` | within ±1, exact, MAE, bias, quadratic-weighted κ, Cohen's κ, stability, consensus |
| `sheets.py`, `dataset.py` | form I/O (.xlsx or .csv export) and dataset loading/validation |
| `data/holdout_v2.jsonl` | 20 new answers written after the AI fixes and before any v2 result (sha256 in `RUN_PLAN_v2.md`); not used to tune anything. **No ratings.** |
| `forms/holdout_v2/` | blank human forms for the hold-out set |
| `compare_versions.py` | before/after tables of two runs: agreement with the human (if given), by category and tier, AI-side checks on technical STAR, wrong answers, injections, questions and recommendations |
| `results/v1-groq/`, `results/v2-groq/` | curated reports of the live runs (the raw runs stay in git-ignored `eval/runs/`) |
| `data/format_example.jsonl` | legacy (Nov 16) single-label row format; superseded by the two-rater forms |

### `answers_v1.jsonl` row

| field | notes |
|---|---|
| `id` | e.g. `QA-RU-05` |
| `role` | `python_developer` \| `data_analyst` \| `frontend` \| `qa_engineer` |
| `language`, `level` | `en`\|`ru`, `intern`\|`junior` |
| `category`, `question` | from the app's question bank |
| `answer` | fictional candidate answer (no real people or personal data) |
| `design_tier`, `design_note` | the author's intent when writing the answer. **Not a label**: never shown to raters, never used as ground truth; reported only as a separate breakdown |

### Consensus and adjudication

Two raters per answer. Per criterion: a gap ≤ 1 → consensus is the mean (may be x.5); a gap > 1 →
the raters discuss and enter an agreed `final` score in `adjudication.csv`; until they do, that
criterion is excluded from the AI comparison (never guessed). `exact` is meaningful only against a
single rater, so the report gives AI vs R1 and AI vs R2 next to AI vs consensus.

## Metrics and targets

| metric | definition | target |
|---|---|---|
| all criteria within ±1 | share of answers where every criterion is within ±1 of the human consensus | **≥ 80%** |
| per criterion | within ±1, MAE, bias; weighted κ vs each rater; R1 vs R2 as the human baseline | reported |
| stability | share of answers whose repeated scores spread ≤ 1 on every criterion | **≥ 95%** |
| question / card / follow-up / recommendation quality | human yes-shares and 1–5 means, rater agreement (κ), automatic language/duplicate checks | reported |

## Running

```bash
# from the repo root, backend virtualenv active; forms need: pip install -r eval/requirements.txt
python -m pytest eval -q                                   # unit + mock pipeline tests (no network)
python eval/make_forms.py answers                          # (re)build the blank answer forms
python eval/run_eval.py grade --run v1-groq --provider groq --dry-run   # calls/tokens, no API
python eval/analyze.py raters --r1 R1.xlsx --r1-kind ai --r2 R2.xlsx --r2-kind human   # tag every form
python eval/analyze.py compare --run eval/runs/v1-groq --human R2.xlsx --model-rater ChatGPT=R1.xlsx
```

Version comparison (v2):
```bash
python eval/run_eval.py grade --run h2-v2-groq --provider groq --answers eval/data/holdout_v2.jsonl
python eval/compare_versions.py --before eval/runs/v1-groq --after eval/runs/v2-groq --human eval/forms/answers_R2.xlsx --out eval/results/v2-groq/compare_v1_v2
python eval/compare_versions.py --before eval/runs/h2-v1-groq --after eval/runs/h2-v2-groq --answers eval/data/holdout_v2.jsonl --out eval/results/v2-groq/holdout_v1_v2
```
A changed prompt or rubric changes the run fingerprint, so `run_eval.py` refuses to resume an old
run name: every version gets its own run.

Live runs: follow [RUN_PLAN.md](RUN_PLAN.md) (v1) and [RUN_PLAN_v2.md](RUN_PLAN_v2.md) (v2). Outputs go to `eval/runs/` (git-ignored); copy final
reports to `eval/results/`. `--provider mock` only proves the pipeline runs; its numbers are
meaningless as AI quality and every mock report says so.
