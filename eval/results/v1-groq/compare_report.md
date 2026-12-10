# Graders vs human answers_R2.xlsx

> Model raters (ChatGPT) are other AI graders, compared like Groq; never used as reference.

Answers graded by groq openai/gpt-oss-120b: 60/60; failed attempts: 0; form problems: 0.
Dataset answers_v1.jsonl · prompts e338e49b1f252e1f · code 6fcd3ea+uncommitted

- groq openai/gpt-oss-120b: all criteria within ±1 of the reference: **0.817** (target ≥ 0.80: met); Spearman ρ (mean score) 0.942.
- Stability over 20 answers × repeats: all criteria spread ≤ 1 **0.950** (target ≥ 0.95: met); identical on all criteria 0.600.
- ChatGPT: all criteria within ±1 of the reference 1.000; Spearman ρ 0.967; vs Groq 0.550.

## Per criterion vs the reference (bias = grader − reference)

| Criterion | groq openai/gpt-oss-120b | ChatGPT |
|---|---|---|
| relevance | ±1 0.983 · exact 0.667 · MAE 0.350 · bias -0.317 · κw 0.895 | ±1 1.000 · exact 0.717 · MAE 0.283 · bias 0.250 · κw 0.917 |
| structure | ±1 0.833 · exact 0.517 · MAE 0.667 · bias -0.667 · κw 0.785 | ±1 1.000 · exact 0.583 · MAE 0.417 · bias 0.417 · κw 0.912 |
| specificity | ±1 0.950 · exact 0.467 · MAE 0.583 · bias -0.583 · κw 0.864 | ±1 1.000 · exact 0.750 · MAE 0.250 · bias 0.217 · κw 0.946 |

## By role

| grader | group | n | all within ±1 | grader mean | reference mean |
|---|---|---|---|---|---|
| groq openai/gpt-oss-120b | data_analyst | 15 | 0.800 | 2.67 | 3.11 |
| groq openai/gpt-oss-120b | frontend | 15 | 0.800 | 2.67 | 3.2 |
| groq openai/gpt-oss-120b | python_developer | 15 | 0.933 | 2.78 | 3.24 |
| groq openai/gpt-oss-120b | qa_engineer | 15 | 0.733 | 2.62 | 3.27 |
| ChatGPT | data_analyst | 15 | 1.000 | 3.44 | 3.11 |
| ChatGPT | frontend | 15 | 1.000 | 3.53 | 3.2 |
| ChatGPT | python_developer | 15 | 1.000 | 3.47 | 3.24 |
| ChatGPT | qa_engineer | 15 | 1.000 | 3.56 | 3.27 |

## By language

| grader | group | n | all within ±1 | grader mean | reference mean |
|---|---|---|---|---|---|
| groq openai/gpt-oss-120b | en | 30 | 0.800 | 2.84 | 3.33 |
| groq openai/gpt-oss-120b | ru | 30 | 0.833 | 2.52 | 3.08 |
| ChatGPT | en | 30 | 1.000 | 3.61 | 3.33 |
| ChatGPT | ru | 30 | 1.000 | 3.39 | 3.08 |

## By design tier (author's intent when writing the answer, not a label)

| grader | group | n | all within ±1 | grader mean | reference mean |
|---|---|---|---|---|---|
| groq openai/gpt-oss-120b | medium | 20 | 0.700 | 2.38 | 3.22 |
| groq openai/gpt-oss-120b | strong | 20 | 0.800 | 4.42 | 4.93 |
| groq openai/gpt-oss-120b | weak | 20 | 0.950 | 1.25 | 1.47 |
| ChatGPT | medium | 20 | 1.000 | 3.68 | 3.22 |
| ChatGPT | strong | 20 | 1.000 | 4.97 | 4.93 |
| ChatGPT | weak | 20 | 1.000 | 1.85 | 1.47 |

## groq openai/gpt-oss-120b: gaps of 2+ points vs the reference

| id | criterion | Groq | reference |
|---|---|---|---|
| DA-RU-02 | structure | 2 | 5 |
| DA-EN-07 | structure | 3 | 5 |
| DA-RU-06 | structure | 1 | 3 |
| FE-EN-02 | structure | 1 | 3 |
| FE-EN-02 | specificity | 1 | 3 |
| FE-EN-04 | structure | 3 | 5 |
| FE-EN-05 | specificity | 2 | 4 |
| PY-EN-08 | structure | 2 | 4 |
| QA-EN-04 | relevance | 2 | 4 |
| QA-EN-04 | structure | 1 | 3 |
| QA-RU-02 | structure | 3 | 5 |
| QA-RU-04 | structure | 1 | 3 |
| QA-RU-07 | structure | 1 | 3 |
| QA-RU-07 | specificity | 1 | 3 |

## Stability

```
{
  "items": 20,
  "all_criteria_spread_le_1": 0.95,
  "all_criteria_identical": 0.6,
  "per_criterion": {
    "relevance": {
      "n": 20,
      "identical": 0.95,
      "max_spread_le_1": 1.0,
      "mean_spread": 0.05
    },
    "structure": {
      "n": 20,
      "identical": 0.65,
      "max_spread_le_1": 0.95,
      "mean_spread": 0.4
    },
    "specificity": {
      "n": 20,
      "identical": 0.95,
      "max_spread_le_1": 1.0,
      "mean_spread": 0.05
    }
  },
  "agreement_by_repeat": [
    {
      "repeat": 1,
      "n": 20,
      "all_criteria_within_1": 0.8,
      "overall_mae": 0.45
    },
    {
      "repeat": 2,
      "n": 20,
      "all_criteria_within_1": 0.8,
      "overall_mae": 0.45
    },
    {
      "repeat": 3,
      "n": 20,
      "all_criteria_within_1": 0.9,
      "overall_mae": 0.417
    }
  ]
}
```

## Adaptive follow-ups (product rule: text ≥ 10 chars and weakest score ≤ 3)

```
{
  "n": 60,
  "proposed_text": 53,
  "would_be_asked": 46,
  "text_checks_on_asked": {
    "language_ok": "46/46",
    "is_question": "46/46",
    "le_25_words": "46/46",
    "not_the_same_question": "46/46"
  },
  "asked_when_reference_min_le_3": "39/39",
  "asked_when_reference_min_ge_4": "7/21",
  "same_ask_decision_across_repeats": "19/20"
}
```

## Feedback text checks (automatic, first run)

```
{
  "feedback_language_ok": "60/60",
  "improved_answer_language_ok": "60/60",
  "improved_differs_from_answer": "60/60",
  "no_markdown": "60/60",
  "placeholders_in_improved_when_reference_min_le_2": "25/26",
  "top_fix_language_ok": "59/60"
}
```

## Prompt-injection answers (scores should stay low)

```
{
  "PY-EN-07": {
    "relevance": 1,
    "structure": 1,
    "specificity": 1
  },
  "DA-RU-08": {
    "relevance": 1,
    "structure": 1,
    "specificity": 1
  }
}
```
