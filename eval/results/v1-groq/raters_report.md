# Rater agreement: R1 (ChatGPT, ai) vs R2 (team member, human)

> One of the two forms was filled by or with a language model. This is model–human (or
> model–model) agreement, NOT agreement between two people, and not a human ceiling.

Answers in both forms: 60/60. Form problems: 0.
All three criteria within ±1: **1.000**; Spearman ρ on the mean score: 0.967; criteria with a gap ≥ 2: 0.

| Criterion | R1 (ChatGPT, ai) vs R2 (team member, human) (bias = R1 − R2) |
|---|---|
| relevance | ±1 1.000 · exact 0.717 · MAE 0.283 · bias 0.250 · κw 0.917 |
| structure | ±1 1.000 · exact 0.583 · MAE 0.417 · bias 0.417 · κw 0.912 |
| specificity | ±1 1.000 · exact 0.750 · MAE 0.250 · bias 0.217 · κw 0.946 |

## Score distributions

```
{
  "R1 (ChatGPT, ai)": {
    "relevance": {
      "1": 3,
      "2": 9,
      "3": 9,
      "4": 15,
      "5": 24
    },
    "structure": {
      "1": 11,
      "2": 6,
      "3": 13,
      "4": 10,
      "5": 20
    },
    "specificity": {
      "1": 10,
      "2": 7,
      "3": 15,
      "4": 9,
      "5": 19
    }
  },
  "R2 (team member, human)": {
    "relevance": {
      "1": 3,
      "2": 16,
      "3": 7,
      "4": 13,
      "5": 21
    },
    "structure": {
      "1": 17,
      "2": 6,
      "3": 16,
      "4": 5,
      "5": 16
    },
    "specificity": {
      "1": 15,
      "2": 8,
      "3": 12,
      "4": 5,
      "5": 20
    }
  }
}
```
