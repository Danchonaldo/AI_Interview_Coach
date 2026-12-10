"""Agreement / stability metrics for comparing AI scores with human ratings.

Pure functions, no I/O. Scores are integers 1-5; a two-rater consensus may be a .5 mean.
"""
from __future__ import annotations

from statistics import mean
from typing import Iterable, Optional

CRITERIA = ("relevance", "structure", "specificity")
SCALE = (1, 2, 3, 4, 5)


def agreement(pairs: list[tuple[float, float]]) -> dict:
    """pairs = [(ai_score, human_score), ...] for one criterion.

    `exact` only makes sense against a single rater: against a .5 consensus it can never be 1.
    """
    if not pairs:
        return {"n": 0, "within_1": None, "exact": None, "mae": None, "bias": None}
    diffs = [ai - h for ai, h in pairs]
    return {
        "n": len(pairs),
        "within_1": round(sum(abs(d) <= 1 for d in diffs) / len(diffs), 3),
        "exact": round(sum(d == 0 for d in diffs) / len(diffs), 3),
        "mae": round(mean(abs(d) for d in diffs), 3),
        "bias": round(mean(diffs), 3),  # >0: first score (AI / rater 1) higher than the second
    }


def stability(runs: list[list[int]]) -> dict:
    """runs = per item, the list of scores from repeated evaluations of the SAME answer."""
    multi = [r for r in runs if len(r) >= 2]
    if not multi:
        return {"n": 0, "identical": None, "max_spread_le_1": None, "mean_spread": None}
    spreads = [max(r) - min(r) for r in multi]
    return {
        "n": len(multi),
        "identical": round(sum(s == 0 for s in spreads) / len(spreads), 3),
        "max_spread_le_1": round(sum(s <= 1 for s in spreads) / len(spreads), 3),
        "mean_spread": round(mean(spreads), 3),
    }


def all_criteria_within_1(items: list[dict]) -> float | None:
    """Share of answers where EVERY criterion is within +-1 of the human score (target >= 0.80)."""
    ok = [all(abs(it["ai"][c] - it["human"][c]) <= 1 for c in CRITERIA) for it in items]
    return round(sum(ok) / len(ok), 3) if ok else None


def weighted_kappa(a: list[int], b: list[int], categories: Iterable[int] = SCALE) -> Optional[float]:
    """Cohen's kappa with quadratic weights for two raters on an ordinal scale.

    1 = perfect agreement, 0 = chance level, < 0 = worse than chance. None when undefined
    (no items, or both raters used a single identical value everywhere).
    """
    cats = list(categories)
    if not a or len(a) != len(b):
        return None
    k, n = len(cats), len(a)
    idx = {c: i for i, c in enumerate(cats)}
    observed = [[0.0] * k for _ in range(k)]
    for x, y in zip(a, b):
        observed[idx[x]][idx[y]] += 1
    row = [sum(r) for r in observed]
    col = [sum(observed[i][j] for i in range(k)) for j in range(k)]
    w = [[((i - j) ** 2) / ((k - 1) ** 2) for j in range(k)] for i in range(k)]
    num = sum(w[i][j] * observed[i][j] for i in range(k) for j in range(k))
    den = sum(w[i][j] * row[i] * col[j] / n for i in range(k) for j in range(k))
    if den == 0:
        return None
    return round(1 - num / den, 3)


def cohen_kappa(a: list, b: list) -> Optional[float]:
    """Unweighted Cohen's kappa for two raters on nominal labels (e.g. yes/no)."""
    if not a or len(a) != len(b):
        return None
    n = len(a)
    labels = sorted(set(a) | set(b), key=str)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in labels)
    if pe == 1:
        return None
    return round((po - pe) / (1 - pe), 3)


def rater_pair(scores_1: list[int], scores_2: list[int]) -> dict:
    """Agreement between two raters on one criterion (same item order)."""
    out = agreement(list(zip(scores_1, scores_2)))
    out["weighted_kappa"] = weighted_kappa(scores_1, scores_2)
    return out


def consensus(s1: int, s2: int, adjudicated: Optional[int] = None) -> Optional[float]:
    """Two-rater consensus for one criterion.

    |s1 - s2| <= 1 -> the mean (may be x.5). A larger gap needs an adjudicated score agreed by
    the raters after discussion; without it the criterion has no consensus (None) and the item
    is excluded from the AI comparison, never guessed.
    """
    if abs(s1 - s2) <= 1:
        return (s1 + s2) / 2
    return float(adjudicated) if adjudicated is not None else None


def _ranks(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1  # average rank for ties
        i = j + 1
    return ranks


def spearman(a: list[float], b: list[float]) -> Optional[float]:
    """Spearman rank correlation (Pearson on average ranks). None if undefined."""
    if len(a) < 3 or len(a) != len(b):
        return None
    ra, rb = _ranks(a), _ranks(b)
    ma, mb = mean(ra), mean(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = sum((x - ma) ** 2 for x in ra)
    vb = sum((y - mb) ** 2 for y in rb)
    if va == 0 or vb == 0:
        return None
    return round(cov / (va * vb) ** 0.5, 3)


def yes_share(values: list[str]) -> Optional[float]:
    vals = [v for v in values if v in ("yes", "no")]
    return round(sum(v == "yes" for v in vals) / len(vals), 3) if vals else None
