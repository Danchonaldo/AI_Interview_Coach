"""Live smoke check of the Groq provider: question generation + grading in English and Russian.

Usage (repo root, backend virtualenv active, LLM key in backend/.env):
    python scripts/groq_live_check.py [--out path/to/result.json]

Makes exactly 6 requests (2 question sets + 4 gradings) on the Groq free plan with FICTIONAL
answers only. Never prints the API key. Exit code 0 = all checks passed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.config import get_settings  # noqa: E402
from app.llm import LLMError, get_provider  # noqa: E402

# Fictional candidates; no real people or companies.
CASES = [
    {
        "lang": "en", "role": "data_analyst", "level": "intern",
        "question": "Tell me about a time you found an unexpected insight in a dataset. What did you do with it?",
        "strong": ("In my second-year course project I analysed 3,000 rows of a fictional bike-rental dataset "
                   "in pandas. My task was to explain why weekend revenue fell. I segmented rentals by hour and "
                   "weather and found that 60% of the drop came from rainy Saturday mornings. I built a Power BI "
                   "chart and suggested a discount for rainy mornings; in the simulated A/B test revenue "
                   "recovered by about 12%, and I learned to check segments before averages."),
        "weak": "I like working with data and I am good at Excel.",
    },
    {
        "lang": "ru", "role": "python_developer", "level": "junior",
        "question": "Расскажите о Python-проекте, которым вы гордитесь. Какую задачу он решал и какова была ваша роль?",
        "strong": ("На учебной практике в вымышленной студии я отвечал за телеграм-бота для записи на занятия. "
                   "Задача была убрать ручную запись через таблицу. Я написал бота на aiogram, хранил данные в "
                   "PostgreSQL и покрыл логику записи тестами на pytest. В итоге время записи сократилось с 5 минут "
                   "до 30 секунд, а ошибок с двойной записью стало на 90% меньше."),
        "weak": "Делал бота, всё работало нормально.",
    },
]

CYRILLIC = re.compile(r"[а-яё]", re.IGNORECASE)


def share_cyrillic(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    return sum(bool(CYRILLIC.match(c)) for c in letters) / max(1, len(letters))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    s = get_settings()
    print(f"provider=groq model={s.groq_model} response_format={s.groq_response_format} "
          f"reasoning_effort={s.groq_reasoning_effort or '-'}")
    try:
        p = get_provider("groq")
    except LLMError as e:
        print(f"NOT CONFIGURED: {e}")
        return 2

    results, ok = [], True

    def check(name: str, cond: bool, detail: str = "") -> None:
        nonlocal ok
        ok &= bool(cond)
        print(f"  [{'PASS' if cond else 'FAIL'}] {name}{' — ' + detail if detail else ''}")

    for case in CASES:
        lang = case["lang"]
        print(f"\n== {lang.upper()} · {case['role']} · {case['level']}")
        entry = {"lang": lang, "role": case["role"]}
        try:
            t = time.perf_counter()
            qs = p.generate_questions(case["role"], lang, case["level"], 6)
            entry["questions_seconds"] = round(time.perf_counter() - t, 2)
            entry["questions"] = [q.model_dump() for q in qs.questions]
            cats = [q.category for q in qs.questions]
            ru_share = sum(share_cyrillic(q.text) for q in qs.questions) / len(qs.questions)
            check("6 questions, schema-valid", len(qs.questions) == 6, f"{entry['questions_seconds']} s")
            check("category mix (>=2 behavioral, >=2 technical)",
                  cats.count("behavioral") >= 2 and cats.count("technical") >= 2, ",".join(cats))
            check("question language", ru_share > 0.6 if lang == "ru" else ru_share < 0.05,
                  f"cyrillic share {ru_share:.2f}")
            for q in qs.questions[:2]:
                print(f"     · ({q.category}) {q.text}")

            evals = {}
            for kind in ("strong", "weak"):
                t = time.perf_counter()
                ev = p.evaluate_answer(case["role"], lang, case["level"], case["question"], case[kind])
                secs = round(time.perf_counter() - t, 2)
                evals[kind] = {**ev.model_dump(), "seconds": secs}
                avg = (ev.relevance + ev.structure + ev.specificity) / 3
                print(f"     {kind}: R{ev.relevance} S{ev.structure} Sp{ev.specificity} avg {avg:.2f} ({secs} s)")
                print(f"       top_fix: {ev.top_fix}")
                fb_ru = share_cyrillic(ev.feedback + ev.top_fix)
                check(f"{kind}: feedback language", fb_ru > 0.6 if lang == "ru" else fb_ru < 0.05,
                      f"cyrillic share {fb_ru:.2f}")
            avg = {k: (v["relevance"] + v["structure"] + v["specificity"]) / 3 for k, v in evals.items()}
            check("strong answer scored higher than weak", avg["strong"] > avg["weak"],
                  f"{avg['strong']:.2f} > {avg['weak']:.2f}")
            check("weak answer gets low specificity (<=2)", evals["weak"]["specificity"] <= 2)
            entry["evaluations"] = evals
        except LLMError as e:
            ok = False
            entry["error"] = {"code": e.code, "message": str(e)}
            print(f"  [FAIL] {e.code}: {e}")
        results.append(entry)

    calls = list(getattr(p, "usage_log", []))
    print(f"\n== Token usage ({len(calls)} API calls, including output retries)")
    print("   #  finish  prompt  completion(reasoning)  total   seconds")
    for i, c in enumerate(calls, 1):
        print(f"  {i:2d}  {c['finish_reason']:<6} {c['prompt_tokens']!s:>7} {c['completion_tokens']!s:>8} "
              f"({c['reasoning_tokens']!s:>5}) {c['total_tokens']!s:>8} {c['seconds']:>8}")
    totals = {k: sum((c.get(k) or 0) for c in calls)
              for k in ("prompt_tokens", "completion_tokens", "reasoning_tokens", "total_tokens")}
    print(f"  total: {totals}")
    if calls:
        print("  rate-limit headers after the last call:", calls[-1]["ratelimit"])

    summary = {"model": s.groq_model, "response_format": s.groq_response_format,
               "reasoning_effort": s.groq_reasoning_effort, "all_passed": ok, "cases": results,
               "api_calls": calls, "token_totals": totals}
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nwritten to {args.out}")
    print("\nLIVE CHECK", "PASSED" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
