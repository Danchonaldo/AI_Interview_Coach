"""Live check of training and simulation modes through the real HTTP API (Russian, fictional CV).

Start the backend with LLM_PROVIDER=mock or groq and a temporary DATABASE_URL, then:
    python scripts/modes_check.py --base http://127.0.0.1:8000 --out modes.json

Simulation (fictional RU CV, 6 personalised questions): weak answers to the first four base
questions so the follow-up limit (3) is reached; every response and GET is scanned for
evaluation data; a re-answer must be refused; finishing must reveal evaluations and give
recommendations. Training: weak answer -> visible evaluation -> retry -> finish.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from personal_interview_check import COMPANY_PATTERNS, FIXTURES, PERSONAL, Api, grounded_numbers  # noqa: E402

EVAL_KEYS = ("relevance", "structure", "specificity", "feedback", "improved_answer", "top_fix", "average")
WEAK = "Не помню точно, вроде делал что-то похожее."
MEDIUM = (
    "В проекте «Дашборд продаж кофейни» я сам писал SQL-запросы к PostgreSQL: считал выручку по дням "
    "недели через GROUP BY и проверял результат на небольшой выборке вручную. Потом вывел график в "
    "Power BI. Сложность была в том, что даты хранились строкой, и мне пришлось приводить их к типу date."
)
FOLLOW_UP_ANSWER = (
    "Я использовал pandas: удалил дубликаты по ID клиента и заполнил пропуски медианой. "
    "Точных цифр по результату не помню."
)
RETRY = (
    "Во время учебного проекта по анализу оттока мне нужно было подготовить данные. Я сам загрузил "
    "таблицу в pandas, удалил дубликаты по ID клиента и заполнил пропуски медианой, а затем проверил, "
    "что число клиентов совпадает с исходной выгрузкой. В итоге модель оттока обучалась на чистых данных, "
    "а я научился сначала проверять качество данных."
)

results: list[tuple[str, bool]] = []


def check(name: str, ok: bool) -> None:
    results.append((name, bool(ok)))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}")


def leaks(payload) -> list[str]:
    found: list[str] = []

    def walk(x, path="$"):
        if isinstance(x, dict):
            if x.get("evaluation") is not None and "evaluation" in x:
                found.append(f"{path}.evaluation")
            for k, v in x.items():
                if k in EVAL_KEYS:
                    found.append(f"{path}.{k}")
                walk(v, f"{path}.{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f"{path}[{i}]")
    walk(payload)
    return found


def post_answer(api: Api, qid: int, text: str):
    return api.req("POST", f"/questions/{qid}/answers", json={"text": text})


def simulation(api: Api, out: dict) -> None:
    print("\n=== SIMULATION (ru, fictional CV) ===")
    pdf = (FIXTURES / "resume_fictional_ru.pdf").read_bytes()
    cv = api.req("POST", "/resumes", files={"file": ("cv_ru.pdf", pdf, "application/pdf")}).json()
    check("upload: no personal data", not any(p in json.dumps(cv, ensure_ascii=False) for p in PERSONAL["ru"]))
    print("  profile:", json.dumps(cv["profile"], ensure_ascii=False))
    r = api.req("POST", "/sessions", json={"role": "data_analyst", "language": "ru", "level": "intern",
                                          "num_questions": 6, "resume_id": cv["id"], "mode": "simulation"})
    check("session 201", r.status_code == 201)
    s = r.json()
    check("mode=simulation, evaluations_hidden", s["mode"] == "simulation" and s["evaluations_hidden"] is True)
    for q in s["questions"]:
        print(f"   {q['position']}. [{q['category']}/{q['source']}/{q['project_ref']}] {q['text']}")
    check(">= 3 of 6 questions from the resume", sum(q["source"] == "resume" for q in s["questions"]) >= 3)
    check("no 'our company' in questions", not any(COMPANY_PATTERNS.search(q["text"]) for q in s["questions"]))
    check("questions are in Russian", all(re.search("[а-яё]", q["text"].lower()) for q in s["questions"]))

    base = [q for q in s["questions"]]
    dialogue = []
    all_leaks: list[str] = []
    for i, q in enumerate(base):
        text = WEAK if i < 4 else MEDIUM
        resp = post_answer(api, q["id"], text)
        body = resp.json()
        all_leaks += leaks(body)
        fu = body.get("follow_up")
        dialogue.append({"q": q["text"], "a": text, "follow_up": fu["text"] if fu else None,
                         "progress": body.get("progress")})
        print(f"\n  Q{q['id']}: {q['text']}\n  A: {text}\n  -> evaluation={body.get('evaluation')} "
              f"follow_up={fu['text'] if fu else None} progress={body.get('progress')}")
        if fu:
            fr = post_answer(api, fu["id"], FOLLOW_UP_ANSWER).json()
            all_leaks += leaks(fr)
            dialogue.append({"q": fu["text"], "a": FOLLOW_UP_ANSWER, "follow_up": None,
                             "progress": fr.get("progress"), "is_follow_up": True})
            print(f"  FOLLOW-UP Q{fu['id']}: {fu['text']}\n  A: {FOLLOW_UP_ANSWER}\n  -> evaluation={fr.get('evaluation')} "
                  f"follow_up={fr['follow_up']}")
            check(f"no follow-up of follow-up (Q{fu['id']})", fr["follow_up"] is None)
    got = api.req("GET", f"/sessions/{s['id']}").json()
    all_leaks += leaks(got)
    all_leaks += leaks(api.req("GET", "/sessions").json())
    check("no evaluation data in any response during simulation", not all_leaks)
    if all_leaks:
        print("  leaks:", all_leaks[:10])
    check("summary hidden before finish", got["summary"] is None)
    check("follow-ups used <= 3", got["follow_ups_used"] <= 3)
    print(f"  follow_ups_used={got['follow_ups_used']} total_questions={len(got['questions'])}")
    check("every follow-up sits right after its parent", all(
        got["questions"][i - 1]["id"] == q["parent_question_id"]
        for i, q in enumerate(got["questions"]) if q["kind"] == "follow_up"))
    rr = post_answer(api, base[0]["id"], MEDIUM)
    check("re-answer refused: 409 REANSWER_NOT_ALLOWED",
          rr.status_code == 409 and rr.json().get("code") == "REANSWER_NOT_ALLOWED")

    fin = api.req("POST", f"/sessions/{s['id']}/finish")
    check("finish 200", fin.status_code == 200)
    done = fin.json()
    answered = [q for q in done["questions"] if q["answer"]]
    check("all evaluations revealed after finish", all(q["answer"]["evaluation"] for q in answered))
    summ = done["summary"]
    recs = summ["recommendations"]
    check("1-3 recommendations", 1 <= len(recs) <= 3)
    ids = {q["id"] for q in answered}
    check("recommendation question_ids are real answered questions", all(set(r["question_ids"]) <= ids for r in recs))
    check("recommendations in Russian", all(re.search("[а-яё]", (r["title"] + r["detail"]).lower()) for r in recs))
    check("no Markdown in report texts", not any("**" in t for q in answered for t in
          (q["answer"]["evaluation"]["improved_answer"], q["answer"]["evaluation"]["feedback"])))
    ungrounded = [q["id"] for q in answered
                  if not grounded_numbers(q["answer"]["evaluation"]["improved_answer"], q["answer"]["text"], q["text"])]
    check("improved answers add no new numbers", not ungrounded)
    check("no 'our company' in improved answers", not any(
        COMPANY_PATTERNS.search(q["answer"]["evaluation"]["improved_answer"]) for q in answered))

    print("\n  --- FINAL REPORT (simulation) ---")
    print("  overall:", summ["overall"], "averages:", summ["averages"],
          "strongest:", summ["strongest_criterion"], "weakest:", summ["weakest_criterion"])
    for r in recs:
        print(f"  * {r['title']} — {r['detail']} (questions {r['question_ids']})")
    for q in answered:
        ev = q["answer"]["evaluation"]
        print(f"\n  [{q['kind']}] {q['text']}\n   A: {q['answer']['text']}\n   "
              f"R/S/Sp {ev['relevance']}/{ev['structure']}/{ev['specificity']} | top_fix: {ev['top_fix']}\n"
              f"   improved: {ev['improved_answer']}")
    out["simulation"] = {"profile": cv["profile"], "questions": s["questions"], "dialogue": dialogue,
                         "final": done}


def training(api: Api, out: dict) -> None:
    print("\n=== TRAINING (ru, no resume) ===")
    s = api.req("POST", "/sessions", json={"role": "data_analyst", "language": "ru", "level": "intern",
                                          "num_questions": 6, "mode": "training"}).json()
    check("training session, evaluations visible", s["mode"] == "training" and s["evaluations_hidden"] is False)
    q = s["questions"][0]
    first = post_answer(api, q["id"], WEAK).json()
    check("evaluation returned right after the answer", first["evaluation"] is not None)
    print(f"  Q: {q['text']}\n  A1: {WEAK}\n   -> {first['evaluation']['relevance']}/{first['evaluation']['structure']}/"
          f"{first['evaluation']['specificity']} top_fix: {first['evaluation']['top_fix']}\n"
          f"   improved: {first['evaluation']['improved_answer']}\n   follow_up: {first['follow_up'] and first['follow_up']['text']}")
    second = post_answer(api, q["id"], RETRY)
    check("retry accepted (201)", second.status_code == 201)
    sev = second.json()["evaluation"]
    print(f"  A2 (retry): {RETRY}\n   -> {sev['relevance']}/{sev['structure']}/{sev['specificity']} "
          f"top_fix: {sev['top_fix']}\n   improved: {sev['improved_answer']}")
    check("retry replaces the evaluation and scores higher", sev["average"] > first["evaluation"]["average"])
    check("retry adds no second follow-up", second.json()["follow_up"] is None)
    check("training improved answers add no new numbers",
          grounded_numbers(first["evaluation"]["improved_answer"], WEAK, q["text"])
          and grounded_numbers(sev["improved_answer"], RETRY, q["text"]))
    fin = api.req("POST", f"/sessions/{s['id']}/finish").json()
    check("training finish has recommendations", len(fin["summary"]["recommendations"]) >= 1)
    for r in fin["summary"]["recommendations"]:
        print(f"  * {r['title']} — {r['detail']} (questions {r['question_ids']})")
    out["training"] = {"first": first, "retry": second.json(), "final_summary": fin["summary"]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--out")
    args = ap.parse_args()
    api = Api(args.base)
    out: dict = {"health": api.req("GET", "/health").json()}
    print("health:", out["health"])
    simulation(api, out)
    training(api, out)
    out["calls"], out["checks"] = api.calls, results
    print(f"\n{sum(ok for _, ok in results)}/{len(results)} checks passed; {len(api.calls)} HTTP calls")
    if args.out:
        Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
