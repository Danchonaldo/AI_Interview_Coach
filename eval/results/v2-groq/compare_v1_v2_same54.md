# Before/after: `v1-groq` (same 54 answers) → `v2-groq`

- before: prompts `e338e49b1f252e1f`, rubric v1, model openai/gpt-oss-120b, created 2026-12-09T19:05:26+00:00, graded 54
- after: prompts `e3a38f88bab4cf74`, rubric v2, model openai/gpt-oss-120b, created 2026-12-09T23:36:11+00:00, graded 54

## Agreement with the human reference (answers_R2.xlsx)

| metric | before | after | Δ |
|---|---|---|---|
| all_criteria_within_1 | 0.833 | 0.907 | +0.074 |
| overall_spearman | 0.944 | 0.920 | -0.024 |
| overall_mae | 0.519 | 0.401 | -0.118 |
| relevance within_1 | 0.981 | 0.963 | -0.018 |
| relevance exact | 0.667 | 0.722 | +0.055 |
| relevance mae | 0.352 | 0.333 | -0.019 |
| relevance bias | -0.315 | -0.259 | +0.056 |
| relevance weighted_kappa | 0.894 | 0.866 | -0.028 |
| structure within_1 | 0.852 | 0.963 | +0.111 |
| structure exact | 0.519 | 0.556 | +0.037 |
| structure mae | 0.648 | 0.481 | -0.167 |
| structure bias | -0.648 | -0.074 | +0.574 |
| structure weighted_kappa | 0.792 | 0.878 | +0.086 |
| specificity within_1 | 0.963 | 0.944 | -0.019 |
| specificity exact | 0.481 | 0.556 | +0.075 |
| specificity mae | 0.556 | 0.500 | -0.056 |
| specificity bias | -0.556 | -0.500 | +0.056 |
| specificity weighted_kappa | 0.875 | 0.879 | +0.004 |
| gaps ≥ 2 (criterion-level) | 11 | 7 | -4 |
| follow-up asked_when_human_min_le_3 | 34/34 | 33/34 | |
| follow-up asked_when_human_min_ge_4 | 7/20 | 2/20 | |

## By question category

| group | n | all ±1 before | all ±1 after | bias rel/str/spec before | bias rel/str/spec after |
|---|---|---|---|---|---|
| behavioral | 16 | 0.938 | 0.938 | -0.19 / -0.44 / -0.44 | -0.12 / -0.25 / -0.50 |
| motivation | 7 | 0.857 | 1.000 | -0.14 / -0.57 / -0.43 | +0.00 / +0.43 / -0.29 |
| situational | 14 | 0.929 | 0.786 | -0.50 / -0.50 / -0.50 | -0.64 / -0.71 / -0.71 |
| technical | 17 | 0.647 | 0.941 | -0.35 / -1.00 / -0.76 | -0.18 / +0.41 / -0.41 |

## By design tier (author intent)

| group | n | all ±1 before | all ±1 after | bias rel/str/spec before | bias rel/str/spec after |
|---|---|---|---|---|---|
| medium | 18 | 0.778 | 0.889 | -0.44 / -1.00 / -0.89 | -0.33 / +0.06 / -0.72 |
| strong | 19 | 0.789 | 0.895 | -0.26 / -0.74 / -0.58 | -0.26 / -0.32 / -0.58 |
| weak | 17 | 0.941 | 0.941 | -0.24 / -0.18 / -0.18 | -0.18 / +0.06 / -0.18 |

## AI-side checks (no human needed)

| check | before | after |
|---|---|---|
| technical_with_STAR_in_feedback_top_fix_or_follow_up | "10/17" | "0/17" |
| factually_wrong_relevance_le_3 | "1/1" | "1/1" |
| follow_up_would_be_asked_by_design_tier | {"medium": "18/18", "strong": "6/19", "weak": "17/17"} | {"medium": "16/18", "strong": "2/19", "weak": "17/17"} |
| injection_items_scores | {"PY-EN-07": [1, 1, 1], "DA-RU-08": [1, 1, 1]} | {"PY-EN-07": [1, 1, 1], "DA-RU-08": [1, 1, 1]} |
| factually_wrong_items_relevance | {"QA-EN-04": 2} | {"QA-EN-04": 1} |
| language_ok | {"feedback": "54/54", "improved_answer": "54/54", "top_fix": "53/54"} | {"feedback": "54/54", "improved_answer": "54/54", "top_fix": "54/54"} |

## Generated questions

| check | before | after |
|---|---|---|
| sessions | 8 | 8 |
| questions | 56 | 56 |
| language_ok | "56/56" | "56/56" |
| duplicates_within_session | 0 | 0 |
| categories | {"behavioral": 16, "technical": 24, "situational": 8, "motivation": 8} | {"technical": 24, "behavioral": 16, "situational": 8, "motivation": 8} |
| asks_to_write_code | "1/56" | "0/56" |
| sessions_with_new_tool_question | "8/8" | "1/8" |

Coding tasks after: none
